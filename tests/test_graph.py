"""Graph tests run on the bundled synthetic dataset and seed labels: fully offline."""

import pytest

from kastell.graph import sparql
from kastell.graph.examples import EXAMPLES


@pytest.fixture(scope="module")
def graph(synthetic_graph):
    return synthetic_graph


def test_every_example_runs(graph):
    for name, query in EXAMPLES.items():
        assert isinstance(sparql.run(graph, query), list), name


def test_three_devices(graph):
    rows = sparql.run(graph, EXAMPLES["queries_per_device"])
    assert {r["device"] for r in rows} == {"dev-laptop00a", "dev-phone000b", "dev-smarttv0c"}


def test_ownership_chain(graph):
    rows = sparql.run(
        graph,
        """SELECT ?company WHERE {
             ?d rdfs:label "www.youtube.com" ; ks:partOfService ?s .
             ?s ks:ownedBy ?c . ?c rdfs:label ?company }""",
    )
    assert rows == [{"company": "Google"}]


def test_ask_query(graph):
    assert sparql.run(graph, 'ASK { ?d a ks:Device ; rdfs:label "dev-smarttv0c" }') is True


@pytest.mark.parametrize(
    "query",
    [
        "DELETE WHERE { ?s ?p ?o }",
        "INSERT DATA { <a:x> <a:y> <a:z> }",
        "DROP ALL",
        "SELECT * WHERE { SERVICE <http://evil.example/sparql> { ?s ?p ?o } }",
        "PREFIX ks: <x:>\nCLEAR ALL",
    ],
)
def test_write_queries_are_refused(graph, query):
    with pytest.raises(sparql.UnsafeQuery):
        sparql.run(graph, query)


@pytest.mark.skip(reason="TODO(victor): write EXAMPLES['tv_companies'], then delete this line")
def test_tv_companies(graph):
    rows = sparql.run(graph, EXAMPLES["tv_companies"])
    companies = {r["company"] for r in rows}
    assert {"Netflix", "Google", "Samsung"} <= companies
    assert len(rows) == len(companies)  # no duplicates


@pytest.mark.parametrize(
    "query",
    [
        "SELECT * { ?d a <http://x/o#Device> . SERVICE <http://e.x/> { ?s ?p ?o } }",
        'SELECT * { ?d ?p "#" . SERVICE <http://e.x/> { ?s ?p ?o } }',
    ],
)
def test_hash_does_not_hide_forbidden_keywords(query):
    with pytest.raises(sparql.UnsafeQuery):
        sparql.check_read_only(query)


def test_service_class_is_allowed():
    sparql.check_read_only("SELECT ?s { ?s a ks:Service }")
