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


def test_shared_service_name_does_not_multiply_company_counts():
    """Two ISPs whose domains the LLM both called "Reverse DNS" must stay separate.

    Before the fix both domains pointed to one ks:service/reverse-dns node owned by both
    companies, so every query was counted for every ISP (148 queries out of 170).
    """
    from datetime import UTC, datetime

    from kastell.classify.models import DomainLabel
    from kastell.graph.build import build_graph
    from kastell.normalize import normalize
    from kastell.storage import DnsRecord

    t = datetime(2006, 8, 25, 19, 31, tzinfo=UTC)
    hosts = ["a.comcast.example", "b.comcast.example", "c.adelphia.example"]
    records = [DnsRecord(t, "dev-test", h, "PTR", "test") for h in hosts]
    labels = {
        h: DomainLabel(
            domain=h, service="Reverse DNS", company=c, category="infrastructure", confidence=0.9
        )
        for h, c in zip(hosts, ["Comcast", "Comcast", "Adelphia"], strict=True)
    }
    g = build_graph(normalize(records, set()), labels)
    rows = sparql.run(g, EXAMPLES["top_companies"])
    assert {r["company"]: r["queries"] for r in rows} == {"Comcast": "2", "Adelphia": "1"}


def test_graph_ignores_cached_labels_of_domains_nobody_queried():
    """After `kastell data purge` the label cache still holds old captures' domains."""
    from datetime import UTC, datetime

    from kastell.classify.models import DomainLabel
    from kastell.graph.build import build_graph
    from kastell.normalize import normalize
    from kastell.storage import DnsRecord

    t = datetime(2005, 3, 30, 8, 47, tzinfo=UTC)
    records = [DnsRecord(t, "dev-new", "www.netbsd.org", "A", "test")]
    labels = {
        h: DomainLabel(domain=h, service=s, company=c, category=cat, confidence=0.9)
        for h, s, c, cat in [
            ("www.netbsd.org", "NetBSD", "NetBSD Foundation", "other"),
            ("old.isp.example", "Reverse DNS", "Old ISP", "infrastructure"),  # old capture
        ]
    }
    g = build_graph(normalize(records, set()), labels)
    domains = sparql.run(g, "SELECT ?d WHERE { ?x a ks:Domain ; rdfs:label ?d }")
    assert domains == [{"d": "www.netbsd.org"}]
    companies = sparql.run(g, "SELECT ?c WHERE { ?x a ks:Company ; rdfs:label ?c }")
    assert companies == [{"c": "NetBSD Foundation"}]
