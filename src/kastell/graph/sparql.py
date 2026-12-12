"""Run SPARQL on the graph, read-only.

Questions in natural language (milestone 7) become SPARQL written by an LLM, so we
must make sure a query can only *read*: SELECT or ASK. rdflib would also accept
INSERT/DELETE updates through a different method, but we check anyway, explicitly.
"""

import re

from rdflib import Graph

PREFIXES = """PREFIX ks: <https://github.com/victortab21/KASTELL/ontology#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
"""

_FORBIDDEN = re.compile(
    r"(?<![:?$])\b(INSERT|DELETE|LOAD|CLEAR|CREATE|DROP|COPY|MOVE|ADD|SERVICE)\b",
    re.IGNORECASE,
)


class UnsafeQuery(ValueError):
    pass


def check_read_only(query: str) -> None:
    """Raise UnsafeQuery unless the query is a single SELECT or ASK."""
    body = re.sub(r"(?im)^\s*(PREFIX|BASE)\b[^\n]*$", "", query)  # ignore prefix lines
    # Blank out string literals and IRIs first: both can contain '#', which would
    # otherwise be read as the start of a comment and hide the rest of the line.
    body = re.sub(r'"[^"\n]*"|<[^<>\s]*>', " ", body)
    body = re.sub(r"#[^\n]*", "", body).strip()  # ignore comments
    if not re.match(r"(?i)^(SELECT|ASK)\b", body):
        raise UnsafeQuery("Only SELECT and ASK queries are allowed.")
    if _FORBIDDEN.search(body):  # SERVICE would let a query call a remote endpoint
        raise UnsafeQuery("The query contains a forbidden keyword.")


def run(graph: Graph, query: str) -> list[dict[str, str]] | bool:
    """Run a read-only query. SELECT -> list of rows (dicts), ASK -> True/False."""
    check_read_only(query)
    if "PREFIX ks:" not in query:
        query = PREFIXES + query
    result = graph.query(query)
    if result.type == "ASK":
        return bool(result.askAnswer)
    return [
        {str(var): ("" if row[var] is None else str(row[var])) for var in result.vars}
        for row in result
    ]
