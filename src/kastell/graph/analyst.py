"""`kastell informe`: an LLM analyst that explores the knowledge graph on its own.

    1. Warm-up: run every example query (devices, categories, companies, hours, trackers)
       and give the results to the LLM as a starting point.
    2. Exploration: the LLM thinks, writes one SPARQL query, sees the result, and decides
       what to look at next. Up to `max_steps` rounds; it can stop earlier.
    3. Report: the LLM writes the final findings as structured JSON (title, key findings,
       sections), which KASTELL renders into the HTML report.

Privacy: the graph only holds pseudonymous device ids and domain names, so that is all
the LLM ever sees. Every query it ran is kept in the result, so each claim can be traced
back to the data.
"""

import json
from dataclasses import dataclass, field

from pydantic import BaseModel
from rdflib import Graph

from kastell.classify.categories import CATEGORIES
from kastell.graph import sparql
from kastell.graph.examples import EXAMPLES
from kastell.graph.nl_query import ONTOLOGY, device_labels

MAX_ROWS = 30  # rows of each query result shown to the LLM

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


def _system_prompt(graph: Graph, max_steps: int) -> str:
    return (
        "You are a network privacy analyst. You investigate a knowledge graph of the DNS"
        " queries made by the devices of one household, to write a report for them.\n"
        + ONTOLOGY.format(categories=", ".join(CATEGORIES))
        + f"\nDevices: {', '.join(device_labels(graph))}.\n"
        f"You can run up to {max_steps} read-only SPARQL SELECT/ASK queries (prefixes ks:,"
        " rdfs:, xsd: are declared). Each turn, answer with JSON"
        ' {"thought": "what you want to find out", "sparql": "the query"}.'
        ' When you have enough, answer {"thought": "...", "sparql": ""}.\n'
        "The report must cover: " + "; ".join(CHECKLIST) + "."
    )


def investigate(graph: Graph, client, max_steps: int = 6, log=print) -> Investigation:
    inv = Investigation()

    warmup = []
    for name, query in EXAMPLES.items():
        result = sparql.run(graph, query)
        warmup.append(f"## {name}\n{query.strip()}\nResult: {_short(result)}")
        inv.steps.append(
            {"thought": f"(warm-up) {name}", "sparql": query.strip(), "result": _short(result)}
        )
    log(f"Warm-up: ran {len(EXAMPLES)} example queries.")

    messages = [
        {"role": "system", "content": _system_prompt(graph, max_steps)},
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
            log(f"Step {i + 1}: done exploring ({step.thought})")
            break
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
        messages.append({"role": "user", "content": feedback})

    messages.append(
        {
            "role": "user",
            "content": 'Now write the report as JSON: {"title": ..., "key_findings":'
            ' [3-6 short sentences with numbers], "sections": [{"heading": ...,'
            ' "paragraphs": [...]}]}. Use only facts from the query results above.',
        }
    )
    raw = client.chat(messages, schema=Findings)
    inv.findings = Findings.model_validate_json(raw)
    log("Report written.")
    return inv
