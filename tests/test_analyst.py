import json

from kastell.graph.analyst import investigate
from kastell.graph.examples import EXAMPLES
from kastell.report.build import analysis_html

FINDINGS = {
    "title": "What your network did tonight",
    "key_findings": ["The smart TV made 33% of its queries to trackers."],
    "sections": [{"heading": "Smart TV", "paragraphs": ["It talks to <Samsung>."]}],
}


class ScriptedLLM:
    def __init__(self, replies):
        self.replies = [json.dumps(r) for r in replies]
        self.calls = []

    def chat(self, messages, schema=None):
        self.calls.append(list(messages))
        return self.replies.pop(0)


def test_analyst_explores_then_reports(synthetic_graph):
    llm = ScriptedLLM(
        [
            {
                "thought": "How many devices?",
                "sparql": "SELECT (COUNT(?d) AS ?n) WHERE { ?d a ks:Device }",
            },
            {"thought": "Try to delete", "sparql": "DELETE WHERE { ?s ?p ?o }"},
            {"thought": "Enough", "sparql": ""},
            FINDINGS,
        ]
    )
    before = len(synthetic_graph)
    inv = investigate(synthetic_graph, llm, max_steps=5, min_steps=2, log=lambda _: None)

    explored = inv.steps[len(EXAMPLES) :]
    assert explored[0]["result"] == '[{"n": "3"}]'
    assert "UnsafeQuery" in explored[1]["error"]
    assert len(synthetic_graph) == before  # nothing was deleted
    assert inv.findings.title == FINDINGS["title"]
    assert "dev-smarttv0c" in llm.calls[0][0]["content"]  # the analyst knows the devices
    assert "3 devices" in llm.calls[0][0]["content"]


def test_analyst_stops_at_max_steps(synthetic_graph):
    step = {"thought": "again", "sparql": "ASK { ?s ?p ?o }"}
    llm = ScriptedLLM([step, step, FINDINGS])
    inv = investigate(synthetic_graph, llm, max_steps=2, log=lambda _: None)
    assert len(inv.steps) == len(EXAMPLES) + 2


def test_analyst_cannot_stop_before_min_steps(synthetic_graph):
    stop = {"thought": "The warm-up is enough", "sparql": ""}
    query = {"thought": "count", "sparql": "ASK { ?s ?p ?o }"}
    llm = ScriptedLLM([stop, query, stop, query, stop, FINDINGS])
    inv = investigate(synthetic_graph, llm, max_steps=6, min_steps=2, log=lambda _: None)

    assert len(inv.steps) == len(EXAMPLES) + 2  # both own queries ran
    assert "Not yet" in llm.calls[1][-1]["content"]  # the first stop was refused
    assert len(llm.calls) == 6  # the third stop was accepted, then the report


def test_analyst_llm_calls_stay_bounded(synthetic_graph):
    """A model that only ever wants to stop costs max_steps + 1 calls, not more."""
    stop = {"thought": "done", "sparql": ""}
    llm = ScriptedLLM([stop, stop, stop, FINDINGS])
    inv = investigate(synthetic_graph, llm, max_steps=3, min_steps=3, log=lambda _: None)
    assert len(llm.calls) == 4
    assert inv.findings.title == FINDINGS["title"]


def test_min_steps_is_capped_at_max_steps(synthetic_graph):
    llm = ScriptedLLM([{"thought": "q", "sparql": "ASK { ?s ?p ?o }"}, FINDINGS])
    investigate(synthetic_graph, llm, max_steps=1, min_steps=5, log=lambda _: None)
    assert "at least 1 queries" in llm.calls[0][0]["content"]


def test_analysis_html_escapes_llm_text():
    page = analysis_html({"model": "m", "findings": FINDINGS, "steps": []})
    assert "&lt;Samsung&gt;" in page
    assert "<Samsung>" not in page
    assert analysis_html(None) == ""


def test_single_device_is_not_called_a_household():
    from rdflib import RDF, RDFS, Graph, Literal

    from kastell.graph.build import KS, uri

    g = Graph()
    g.add((uri("device", "dev-only"), RDF.type, KS.Device))
    g.add((uri("device", "dev-only"), RDFS.label, Literal("dev-only")))
    llm = ScriptedLLM([FINDINGS])
    investigate(g, llm, max_steps=0, log=lambda _: None)
    assert "ONE device" in llm.calls[0][0]["content"]


def test_prompt_has_capture_window_p2p_hint_and_sparql_tips(synthetic_graph):
    from kastell.graph.analyst import capture_window

    window = capture_window(synthetic_graph)
    assert "UTC (" in window and "minutes)" in window
    llm = ScriptedLLM([FINDINGS])
    investigate(synthetic_graph, llm, max_steps=0, log=lambda _: None)
    system = llm.calls[0][0]["content"]
    assert window in system
    assert "peer-to-peer" in system
    assert "?dom rdfs:label ?domain" in system  # how to get a name, not an empty URI


def test_capture_window_of_short_capture():
    from datetime import UTC, datetime, timedelta

    from kastell.graph.analyst import capture_window
    from kastell.graph.build import build_graph
    from kastell.normalize import normalize
    from kastell.storage import DnsRecord

    t = datetime(2006, 8, 25, 19, 31, tzinfo=UTC)
    recs = [DnsRecord(t + timedelta(minutes=m), "dev-x", "a.example", "A", "t") for m in (0, 5)]
    g = build_graph(normalize(recs, set()), {})
    assert capture_window(g) == "2006-08-25 19:31 to 2006-08-25 19:36 UTC (5 minutes)"


def test_spanish_report_is_requested():
    llm = ScriptedLLM([FINDINGS])
    from rdflib import Graph

    investigate(Graph(), llm, max_steps=0, log=lambda _: None, language="es")
    assert "castellano" in llm.calls[-1][-1]["content"]
