"""Classify domains: cache first, then the LLM in batches, with the blocklist as a hint.

domains ──► in cache? ──yes──► done (0 LLM calls)
               │no
               ▼
        LLM, 50 domains per call, JSON validated with pydantic, retried if invalid
        (blocklisted domains are marked in the prompt as a hint, not as the answer)
               │
               ▼
          save to cache

Blocklist modes:
  "hint"     (default) the LLM classifies everything and sees which domains are listed.
             Measured on eval/labels.csv this is more accurate than trusting the list,
             because hosts lists also block telemetry and CDN domains.
  "shortcut" listed domains are labelled "ads_tracking" without asking the LLM: fewer calls.
  "ignore"   the LLM never sees the list (used by `kastell eval run` to measure the LLM alone).
With no LLM (client is None), listed domains are always labelled from the list.
"""

from dataclasses import dataclass, field

from pydantic import ValidationError

from kastell.classify.blocklist import is_listed
from kastell.classify.cache import LabelCache
from kastell.classify.llm_client import LLMClient
from kastell.classify.models import DomainLabel, LabelBatch
from kastell.classify.prompts import system_prompt, user_prompt


@dataclass
class ClassifyStats:
    from_cache: int = 0
    from_blocklist: int = 0
    hinted: int = 0  # blocklisted domains sent to the LLM with a hint
    from_llm: int = 0
    llm_calls: int = 0
    failed: list[str] = field(default_factory=list)


BLOCKLIST_MODES = ("hint", "shortcut", "ignore")


def classify_batch(
    client: LLMClient,
    domains: list[str],
    max_attempts: int = 3,
    listed: set[str] | frozenset[str] = frozenset(),
) -> tuple[list[DomainLabel], int]:
    """Ask the LLM about up to ~50 domains. Returns (labels, number of calls made).

    On invalid JSON we tell the model what was wrong and ask again (same conversation),
    and if some domains are missing from a valid answer we ask again for just those.
    """
    messages = [
        {"role": "system", "content": system_prompt()},
        {"role": "user", "content": user_prompt(domains, listed)},
    ]
    pending = set(domains)
    labels: list[DomainLabel] = []
    calls = 0
    while pending and calls < max_attempts:
        answer = client.chat(messages, schema=LabelBatch)
        calls += 1
        messages.append({"role": "assistant", "content": answer})
        try:
            batch = LabelBatch.model_validate_json(answer)
        except ValidationError as err:
            first_error = err.errors()[0]
            messages.append(
                {
                    "role": "user",
                    "content": f"Invalid answer ({first_error['msg']} at {first_error['loc']}). "
                    "Reply again with valid JSON only.",
                }
            )
            continue
        for label in batch.results:
            if label.domain in pending:  # ignore domains we did not ask about
                labels.append(label)
                pending.discard(label.domain)
        if pending:
            messages.append(
                {"role": "user", "content": "You missed these domains:\n" + "\n".join(pending)}
            )
    return labels, calls


def classify_domains(
    domains: list[str],
    cache: LabelCache,
    client: LLMClient | None,
    blocklist: set[str],
    batch_size: int = 50,
    blocklist_mode: str = "hint",
    model_name: str = "",
) -> ClassifyStats:
    if blocklist_mode not in BLOCKLIST_MODES:
        raise ValueError(f"blocklist_mode must be one of {BLOCKLIST_MODES}, not {blocklist_mode!r}")
    stats = ClassifyStats()
    domains = sorted(set(domains))

    cached = cache.get(domains)
    stats.from_cache = len(cached)
    todo = [d for d in domains if d not in cached]
    listed = set() if blocklist_mode == "ignore" else {d for d in todo if is_listed(d, blocklist)}

    if listed and (blocklist_mode == "shortcut" or client is None):
        cache.put(
            [
                DomainLabel(
                    domain=d, service=d, company="Unknown", category="ads_tracking", confidence=1.0
                )
                for d in sorted(listed)
            ],
            source="blocklist",
        )
        stats.from_blocklist = len(listed)
        todo = [d for d in todo if d not in listed]
        listed = set()
    stats.hinted = len(listed)

    if client is None:  # LLM disabled: whatever is left stays unclassified
        stats.failed = todo
        return stats

    for start in range(0, len(todo), batch_size):
        chunk = todo[start : start + batch_size]
        labels, calls = classify_batch(client, chunk, listed=listed & set(chunk))
        cache.put(labels, source="llm", model=model_name)
        stats.llm_calls += calls
        stats.from_llm += len(labels)
        stats.failed += sorted(set(chunk) - {lb.domain for lb in labels})
    return stats
