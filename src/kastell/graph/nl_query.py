"""Questions in natural language -> SPARQL -> answer.

    question ──LLM──► SPARQL ──check read-only──► run on graph ──LLM──► answer
                        ▲                              │
                        └──── error? tell the LLM ◄────┘   (one retry)

The SPARQL is always returned with the answer, so anyone can check that the answer comes
from the data and not from the model's imagination.
"""

from dataclasses import dataclass

from pydantic import BaseModel, ValidationError
from rdflib import Graph

from kastell.classify.categories import CATEGORIES
from kastell.graph import sparql
from kastell.graph.examples import EXAMPLES


class SparqlReply(BaseModel):
    sparql: str


class AnswerReply(BaseModel):
    answer: str


@dataclass
class NLAnswer:
    question: str
    sparql: str
    result: list[dict[str, str]] | bool | None
    answer: str
    error: str = ""


ONTOLOGY = """Ontology (prefix ks:, labels with rdfs:label):
  ks:Device  --ks:madeQuery-->     ks:Query
  ks:Query   --ks:forDomain-->     ks:Domain
  ks:Query   --ks:atTime-->        xsd:dateTime (UTC)
  ks:Query   --ks:onBlocklist-->   true (only when the host is on a tracker blocklist)
  ks:Domain  --ks:partOfService--> ks:Service
  ks:Domain  --ks:hasCategory-->   ks:Category
  ks:Service --ks:ownedBy-->       ks:Company
Every node has rdfs:label: devices are pseudonyms like "dev-phone000b", domains are host
names like "www.youtube.com", companies are names like "Google", categories are one of:
{categories}"""


# Mistakes small models make with this ontology, written as rules they can follow.
SPARQL_TIPS = """SPARQL rules:
- Every variable you SELECT or GROUP BY must be bound in WHERE. Nodes are URIs: to get a
  name, add its label, e.g. ?q ks:forDomain ?dom . ?dom rdfs:label ?domain .
- Count queries with COUNT(?q), not COUNT(?dom), unless you want distinct domains."""

# Languages the LLM can write the report in (`--es`). Keys are what the CLI passes.
LANGUAGES = {"en": "English", "es": "Spanish from Spain (castellano)"}


def device_labels(graph: Graph) -> list[str]:
    rows = sparql.run(graph, "SELECT DISTINCT ?d WHERE { ?x a ks:Device ; rdfs:label ?d }")
    return sorted(r["d"] for r in rows)


def sparql_prompt(graph: Graph) -> str:
    examples = "\n\n".join(f"# {name}\n{q.strip()}" for name, q in EXAMPLES.items())
    return (
        "You translate questions about a home network into SPARQL 1.1 for rdflib.\n"
        + ONTOLOGY.format(categories=", ".join(CATEGORIES))
        + f"\nDevices in this graph: {', '.join(device_labels(graph))}."
        " Map descriptions to them (\"smart TV\" -> the one containing 'tv').\n"
        + SPARQL_TIPS
        + "\nWrite ONE read-only SELECT or ASK query. Prefixes ks:, rdfs: and xsd: are"
        ' already declared. Answer with JSON: {"sparql": "..."}.\n\nExamples:\n' + examples
    )


def ask(question: str, graph: Graph, client, max_rows: int = 50) -> NLAnswer:
    messages = [
        {"role": "system", "content": sparql_prompt(graph)},
        {"role": "user", "content": question},
    ]
    query, result, error = "", None, ""
    for _attempt in range(2):  # first try + one retry with the error as feedback
        raw = client.chat(messages, schema=SparqlReply)
        messages.append({"role": "assistant", "content": raw})
        try:
            query = SparqlReply.model_validate_json(raw).sparql
            result = sparql.run(graph, query)
            error = ""
            break
        except Exception as err:
            # bad JSON, a write query, or SPARQL that rdflib can't parse: all mean "try again"
            error = f"{type(err).__name__}: {err}"[:300]
            messages.append(
                {"role": "user", "content": f"That failed ({error}). Send a corrected query."}
            )
    if error:
        return NLAnswer(question, query, None, "I could not build a valid query.", error)

    shown = result if isinstance(result, bool) else result[:max_rows]
    raw = client.chat(
        [
            {
                "role": "system",
                "content": "Answer the user's question in one or two sentences, in the"
                " question's language, using ONLY the query result given. If the result is"
                ' empty, say so. Answer with JSON: {"answer": "..."}.',
            },
            {
                "role": "user",
                "content": f"Question: {question}\nSPARQL: {query}\nResult: {shown}",
            },
        ],
        schema=AnswerReply,
    )
    try:
        answer = AnswerReply.model_validate_json(raw).answer
    except ValidationError:
        answer = raw.strip()
    return NLAnswer(question, query, result, answer)
