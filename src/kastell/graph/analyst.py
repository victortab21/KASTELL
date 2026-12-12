"""`kastell informe`: an LLM analyst that explores the knowledge graph on its own.

    1. Warm-up: run every example query (devices, categories, companies, hours, trackers)
       and give the results to the LLM as a starting point.
    2. Exploration: the LLM thinks, writes one SPARQL query, sees the result, and decides
       what to look at next. Up to `max_steps` rounds. It may only stop after running
       `min_steps` queries of its own: small models tend to stop right after the warm-up,
       because the warm-up already looks like "enough" to them.
    3. Report: the LLM writes the final findings as structured JSON (title, key findings,
       sections), which KASTELL renders into the HTML report.

Privacy: the graph only holds pseudonymous device ids and domain names, so that is all
the LLM ever sees. Every query it ran is kept in the result, so each claim can be traced
back to the data.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime

from pydantic import BaseModel
from rdflib import Graph

from kastell.classify.categories import CATEGORIES
from kastell.graph import sparql
from kastell.graph.examples import EXAMPLES
from kastell.graph.nl_query import LANGUAGES, ONTOLOGY, SPARQL_TIPS, device_labels

MAX_ROWS = 30  # rows of each query result shown to the LLM
MIN_STEPS = 3  # own queries the analyst must run before it may write the report

# Angles the warm-up does not cover, suggested to the analyst so it digs deeper.
IDEAS = [
    "per device and hour: when does each device talk to ads_tracking domains?",
    "the top domains of the most tracked device, with their company",
    "which companies reach more than one device",
    "activity at night (00:00-06:00) per device",
    "domains with category 'unknown' or no company: what could they be?",
]

# What the final report must cover.
CHECKLIST = [
    "an overview of the whole network",
    "each device: what it is mostly used for and when",
    "who receives data: advertising and analytics companies per device",
    "patterns over time (busy slots, quiet slots, differences between devices)",
    "anything surprising (e.g. a TV talking to trackers or to unexpected companies)",
    # TODO(victor): add one more thing the analyst must cover, for example
    # "a recommendation for each device to reduce tracking". Then run `kastell informe`
    # and check that the new topic appears in the report.
]


class Step(BaseModel):
    thought: str  # what the analyst wants to find out next
    sparql: str  # empty string = "I have enough, write the report"


class Section(BaseModel):
    heading: str
    paragraphs: list[str]


class Findings(BaseModel):
    title: str
    key_findings: list[str]
    sections: list[Section]


@dataclass
class Investigation:
    steps: list[dict] = field(default_factory=list)  # thought, sparql, result or error
    findings: Findings | None = None


def _short(result) -> str:
    if isinstance(result, bool):
        return str(result)
    text = json.dumps(result[:MAX_ROWS], ensure_ascii=False)
    more = f" (+{len(result) - MAX_ROWS} more rows)" if len(result) > MAX_ROWS else ""
    return text + more


def capture_window(graph: Graph) -> str:
    """ "2006-08-25 19:31 to 19:36 UTC (5 minutes)": how long the capture really lasted."""
    rows = sparql.run(
        graph,
        "SELECT (MIN(?t) AS ?first) (MAX(?t) AS ?last) WHERE { ?q ks:atTime ?t }",
    )
    if not rows or "first" not in rows[0]:
        return "unknown (no queries)"
    first, last = (datetime.fromisoformat(rows[0][k]) for k in ("first", "last"))
    minutes = round((last - first).total_seconds() / 60)
    return f"{first:%Y-%m-%d %H:%M} to {last:%Y-%m-%d %H:%M} UTC ({minutes} minutes)"


def _system_prompt(graph: Graph, max_steps: int, min_steps: int) -> str:
    devices = device_labels(graph)
    scope = (
        "ONE device (not a household: describe it as a single device)"
        if len(devices) == 1
        else f"{len(devices)} devices of one network"
    )
    return (
        "You are a network privacy analyst. You investigate a knowledge graph of the DNS"
        f" queries made by {scope}, to write a report for its owner.\n"
        + ONTOLOGY.format(categories=", ".join(CATEGORIES))
        + f"\nDevices: {', '.join(devices)}.\n"
        f"Capture window: {capture_window(graph)}. Nothing is known outside it: do not call"
        " a device idle or automated just because the capture is short.\n"
        "Many host names of residential ISPs (reverse DNS of home connections) usually mean"
        " a peer-to-peer app (Skype, BitTorrent, online games) talking to other users. Say"
        " so before suspecting a network scan.\n" + SPARQL_TIPS + "\n"
        f"You can run up to {max_steps} read-only SPARQL SELECT/ASK queries (prefixes ks:,"
        " rdfs:, xsd: are declared). Each turn, answer with JSON"
        ' {"thought": "what you want to find out", "sparql": "the query"}.'
        "\nThe starting facts are only a summary everybody already has. Your job is to find"
        " what they do NOT show: combine devices, hours, categories and companies.\n"
        f"You must run at least {min_steps} queries of your own before you stop."
        ' Then, when you have enough, answer {"thought": "...", "sparql": ""}.\n'
        "Ideas to investigate: " + "; ".join(IDEAS) + ".\n"
        "The report must cover: " + "; ".join(CHECKLIST) + "."
    )


def _keep_digging(done: int, min_steps: int) -> str:
    return (
        f"Not yet: you have run {done} of the {min_steps} queries required before the"
        " report. Pick something the starting facts do not answer, for example: "
        + IDEAS[done % len(IDEAS)]
    )


def investigate(
    graph: Graph,
    client,
    max_steps: int = 6,
    min_steps: int = MIN_STEPS,
    log=print,
    language: str = "en",
) -> Investigation:
    """Explore the graph with at most `max_steps` + 1 LLM calls (the +1 is the report).

    A refused early stop uses up a step too, so the free-tier quota stays bounded.
    """
    inv = Investigation()
    min_steps = max(0, min(min_steps, max_steps))
    done = 0  # queries the analyst actually ran (warm-up not included)

    warmup = []
    for name, query in EXAMPLES.items():
        result = sparql.run(graph, query)
        warmup.append(f"## {name}\n{query.strip()}\nResult: {_short(result)}")
        inv.steps.append(
            {"thought": f"(warm-up) {name}", "sparql": query.strip(), "result": _short(result)}
        )
    log(f"Warm-up: ran {len(EXAMPLES)} example queries.")

    messages = [
        {"role": "system", "content": _system_prompt(graph, max_steps, min_steps)},
        {"role": "user", "content": "Starting facts:\n\n" + "\n\n".join(warmup)},
    ]
    for i in range(max_steps):
        raw = client.chat(messages, schema=Step)
        messages.append({"role": "assistant", "content": raw})
        try:
            step = Step.model_validate_json(raw)
        except ValueError:
            messages.append({"role": "user", "content": "Invalid JSON. Use the format."})
            continue
        if not step.sparql.strip():
            if done >= min_steps:
                log(f"Step {i + 1}: done exploring ({step.thought})")
                break
            log(f"Step {i + 1}: wanted to stop after {done} queries; asked to keep digging.")
            messages.append({"role": "user", "content": _keep_digging(done, min_steps)})
            continue
        log(f"Step {i + 1}: {step.thought}")
        record = {"thought": step.thought, "sparql": step.sparql}
        try:
            result = sparql.run(graph, step.sparql)
            record["result"] = _short(result)
            feedback = f"Result: {record['result']}"
        except Exception as err:  # bad SPARQL or a refused write query
            record["error"] = f"{type(err).__name__}: {err}"[:300]
            feedback = f"The query failed: {record['error']}"
        inv.steps.append(record)
        done += 1
        messages.append({"role": "user", "content": feedback})

    messages.append(
        {
            "role": "user",
            "content": 'Now write the report as JSON: {"title": ..., "key_findings":'
            ' [3-6 short sentences with numbers], "sections": [{"heading": ...,'
            ' "paragraphs": [...]}]}. Use only facts from the query results above.'
            f" Write every text value in {LANGUAGES[language]}; keep the JSON keys in"
            " English.",
        }
    )
    raw = client.chat(messages, schema=Findings)
    inv.findings = Findings.model_validate_json(raw)
    log("Report written.")
    return inv
