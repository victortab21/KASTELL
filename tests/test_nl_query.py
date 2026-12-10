import json

import pytest

from kastell.graph import sparql
from kastell.graph.nl_query import ask
from kastell.graph.nl_questions import QUESTIONS, is_correct


@pytest.mark.parametrize("item", QUESTIONS, ids=[q["question"] for q in QUESTIONS])
def test_reference_queries_give_expected_answers(synthetic_graph, item):
    result = sparql.run(synthetic_graph, item["sparql"])
    assert is_correct(result, item["expected"])


class FakeLLM:
    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []

    def chat(self, messages, schema=None):
        self.calls.append(list(messages))
        return self.answers.pop(0)


GOOD = "SELECT DISTINCT ?device WHERE { ?d a ks:Device ; rdfs:label ?device }"


def test_ask_returns_sparql_result_and_answer(synthetic_graph):
    llm = FakeLLM([json.dumps({"sparql": GOOD}), json.dumps({"answer": "Three devices."})])
    out = ask("Which devices are there?", synthetic_graph, llm)
    assert out.sparql == GOOD
    assert len(out.result) == 3
    assert out.answer == "Three devices."
    assert "dev-phone000b" in llm.calls[0][0]["content"]  # prompt lists the real devices


def test_bad_sparql_is_retried_with_the_error(synthetic_graph):
    llm = FakeLLM(
        [
            json.dumps({"sparql": "SELECT WHERE {"}),
            json.dumps({"sparql": GOOD}),
            json.dumps({"answer": "ok"}),
        ]
    )
    out = ask("Which devices?", synthetic_graph, llm)
    assert out.error == ""
    assert "failed" in llm.calls[1][-1]["content"]


def test_write_query_from_the_llm_is_never_run(synthetic_graph):
    delete = json.dumps({"sparql": "DELETE WHERE { ?s ?p ?o }"})
    before = len(synthetic_graph)
    out = ask("Delete everything", synthetic_graph, FakeLLM([delete, delete]))
    assert out.result is None
    assert "UnsafeQuery" in out.error
    assert len(synthetic_graph) == before


def test_is_correct():
    rows = [{"device": "a", "n": "3"}, {"device": "b", "n": "2"}]
    assert is_correct(rows, ["a", "b"])
    assert not is_correct(rows, ["a"])
    assert is_correct([{"n": "35"}], ["35"])
    assert is_correct(True, True)
    assert not is_correct([], ["x"])
