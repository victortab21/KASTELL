"""Ten benchmark questions over the synthetic dataset, with a reference SPARQL query and
the expected answer.

* tests/test_nl_query.py checks that each reference query really gives that answer.
* `kastell ask --benchmark` asks an LLM the same questions and scores its SPARQL by
  *execution accuracy*: does its query return the expected values? (Two different
  queries can be equally right, so we compare results, not query text.)

The expected answers only hold for the synthetic graph that `benchmark_graph()` builds
(the same one `kastell demo` uses), never for the user's own captures or LLM labels.
"""

from pathlib import Path

QUESTIONS = [
    {
        "question": "Which device made the most DNS queries?",
        "sparql": """SELECT ?device (COUNT(?q) AS ?n) WHERE {
  ?d a ks:Device ; rdfs:label ?device ; ks:madeQuery ?q }
GROUP BY ?device ORDER BY DESC(?n) LIMIT 1""",
        "expected": ["dev-smarttv0c"],
    },
    {
        "question": "Which device contacted the most trackers?",
        "sparql": """SELECT ?device (COUNT(?q) AS ?n) WHERE {
  ?d rdfs:label ?device ; ks:madeQuery ?q . ?q ks:forDomain ?dom .
  ?dom ks:hasCategory ?c . ?c rdfs:label "ads_tracking" }
GROUP BY ?device ORDER BY DESC(?n) LIMIT 1""",
        "expected": ["dev-smarttv0c"],
    },
    {
        "question": "Which companies did the phone contact?",
        "sparql": """SELECT DISTINCT ?company WHERE {
  ?d rdfs:label "dev-phone000b" ; ks:madeQuery ?q . ?q ks:forDomain ?dom .
  ?dom ks:partOfService ?s . ?s ks:ownedBy ?c . ?c rdfs:label ?company }""",
        "expected": [
            "Amazon",
            "ByteDance",
            "Discord",
            "Google",
            "Meta",
            "Microsoft",
            "Netflix",
            "Reddit",
            "Telegram",
            "X Corp",
        ],
    },
    {
        "question": "Which company received the most queries overall?",
        "sparql": """SELECT ?company (COUNT(?q) AS ?n) WHERE {
  ?q ks:forDomain ?dom . ?dom ks:partOfService ?s . ?s ks:ownedBy ?c .
  ?c rdfs:label ?company }
GROUP BY ?company ORDER BY DESC(?n) LIMIT 1""",
        "expected": ["Microsoft"],
    },
    {
        "question": "How many different domains did the laptop look up?",
        "sparql": """SELECT (COUNT(DISTINCT ?dom) AS ?n) WHERE {
  ?d rdfs:label "dev-laptop00a" ; ks:madeQuery ?q . ?q ks:forDomain ?dom }""",
        "expected": ["35"],
    },
    {
        "question": "What is the most frequent category for the phone?",
        "sparql": """SELECT ?category (COUNT(?q) AS ?n) WHERE {
  ?d rdfs:label "dev-phone000b" ; ks:madeQuery ?q . ?q ks:forDomain ?dom .
  ?dom ks:hasCategory ?c . ?c rdfs:label ?category }
GROUP BY ?category ORDER BY DESC(?n) LIMIT 1""",
        "expected": ["social_media"],
    },
    {
        "question": "Did the smart TV contact any domain owned by Meta?",
        "sparql": """ASK { ?d rdfs:label "dev-smarttv0c" ; ks:madeQuery ?q .
  ?q ks:forDomain ?dom . ?dom ks:partOfService ?s . ?s ks:ownedBy ?c .
  ?c rdfs:label "Meta" }""",
        "expected": True,
    },
    {
        "question": "In which hour (UTC) were the most queries made?",
        "sparql": """SELECT ?hour (COUNT(?q) AS ?n) WHERE {
  ?q a ks:Query ; ks:atTime ?t . BIND(HOURS(?t) AS ?hour) }
GROUP BY ?hour ORDER BY DESC(?n) LIMIT 1""",
        "expected": ["19"],
    },
    {
        "question": "Which devices used messaging services?",
        "sparql": """SELECT DISTINCT ?device WHERE {
  ?d rdfs:label ?device ; ks:madeQuery ?q . ?q ks:forDomain ?dom .
  ?dom ks:hasCategory ?c . ?c rdfs:label "messaging" }""",
        "expected": ["dev-laptop00a", "dev-phone000b"],
    },
    {
        "question": "How many queries went to advertising or tracking domains in total?",
        "sparql": """SELECT (COUNT(?q) AS ?n) WHERE {
  ?q ks:forDomain ?dom . ?dom ks:hasCategory ?c . ?c rdfs:label "ads_tracking" }""",
        "expected": ["471"],
    },
    # TODO(victor): add an 11th question here, copying the shape of the ones above:
    #   "question": something you would like to ask (e.g. "Which domains did the laptop
    #   contact for updates?"), "sparql": a query that answers it, "expected": the answer.
    #   Run `pytest tests/test_nl_query.py` to check your expected answer is right.
]


def is_correct(result, expected) -> bool:
    """True if some column of the result holds exactly the expected values."""
    if isinstance(expected, bool) or isinstance(result, bool):
        return result == expected
    if not result:
        return False
    want = set(expected)
    return any({row[col] for row in result} == want for col in result[0])


def benchmark_graph(work_dir: Path):
    """Build the graph the expected answers refer to: synthetic capture, seed labels and
    the sample blocklist, with no LLM. `work_dir` holds a throwaway label cache."""
    from kastell.classify.blocklist import load_blocklist
    from kastell.classify.cache import LabelCache
    from kastell.classify.classifier import classify_domains
    from kastell.classify.models import DomainLabel
    from kastell.graph.build import build_graph
    from kastell.normalize import normalize
    from kastell.storage import DnsRecord

    lines = Path("examples/sample_capture.jsonl").read_text(encoding="utf-8").splitlines()
    blocklist = load_blocklist("examples/blocklist_sample.txt")
    queries = normalize([DnsRecord.from_json(x) for x in lines], blocklist)

    cache = LabelCache(Path(work_dir) / "benchmark-labels.sqlite")
    seed = Path("examples/domain_labels.jsonl").read_text(encoding="utf-8").splitlines()
    cache.put([DomainLabel.model_validate_json(x) for x in seed], source="manual")
    classify_domains([q.qname for q in queries], cache, None, blocklist)  # blocklist labels

    labels = {lb.domain: lb for lb, _ in cache.all()}
    cache.conn.close()  # so the folder can be deleted, also on Windows
    return build_graph(queries, labels)
