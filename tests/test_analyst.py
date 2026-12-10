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
    inv = investigate(synthetic_graph, llm, max_steps=5, log=lambda _: None)

    explored = inv.steps[len(EXAMPLES) :]
    assert explored[0]["result"] == '[{"n": "3"}]'
    assert "UnsafeQuery" in explored[1]["error"]
    assert len(synthetic_graph) == before  # nothing was deleted
    assert inv.findings.title == FINDINGS["title"]
    assert "dev-smarttv0c" in llm.calls[0][0]["content"]  # the analyst knows the devices


def test_analyst_stops_at_max_steps(synthetic_graph):
    step = {"thought": "again", "sparql": "ASK { ?s ?p ?o }"}
    llm = ScriptedLLM([step, step, FINDINGS])
    inv = investigate(synthetic_graph, llm, max_steps=2, log=lambda _: None)
    assert len(inv.steps) == len(EXAMPLES) + 2


def test_analysis_html_escapes_llm_text():
    page = analysis_html({"model": "m", "findings": FINDINGS, "steps": []})
    assert "&lt;Samsung&gt;" in page
    assert "<Samsung>" not in page
    assert analysis_html(None) == ""
