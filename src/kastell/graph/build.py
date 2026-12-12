"""Build the knowledge graph (RDF) from normalised queries and domain labels.

    Device --madeQuery--> Query --forDomain--> Domain --partOfService--> Service
                            |                   |                             |
                          atTime           hasCategory --> Category        ownedBy --> Company

Every thing gets a URI under the KASTELL namespace, e.g.
    ks:device/dev-phone000b   ks:domain/www.youtube.com   ks:company/google
    ks:service/google/youtube  (a service always belongs to one company)
"""

import re

from rdflib import RDF, RDFS, XSD, Graph, Literal, Namespace, URIRef

from kastell.classify.categories import CATEGORIES
from kastell.classify.models import DomainLabel
from kastell.normalize import NormalizedQuery

KS = Namespace("https://github.com/victortab21/KASTELL/ontology#")
DATA = "https://github.com/victortab21/KASTELL/data/"


def slug(text: str) -> str:
    """ "Universidad Politécnica de Madrid" -> "universidad-polit-cnica-de-madrid"."""
    return re.sub(r"[^a-z0-9.]+", "-", text.lower()).strip("-") or "unknown"


def uri(kind: str, name: str) -> URIRef:
    return URIRef(f"{DATA}{kind}/{slug(name)}")


def build_graph(queries: list[NormalizedQuery], labels: dict[str, DomainLabel]) -> Graph:
    g = Graph()
    g.bind("ks", KS)

    for name, description in CATEGORIES.items():
        category = uri("category", name)
        g.add((category, RDF.type, KS.Category))
        g.add((category, RDFS.label, Literal(name)))
        g.add((category, RDFS.comment, Literal(description)))

    # Only domains that some stored query asked for. The label cache keeps labels from
    # earlier captures (even after `kastell data purge`), and they must not leak in.
    queried = {q.qname for q in queries}
    for host, label in labels.items():
        if host not in queried:
            continue
        domain, company = uri("domain", host), uri("company", label.company)
        # One service node per (company, service): the LLM often gives generic names like
        # "Reverse DNS" to many ISPs. A shared node would be owned by all of them, and each
        # query would be counted once per company.
        service = URIRef(f"{DATA}service/{slug(label.company)}/{slug(label.service)}")
        g.add((domain, RDF.type, KS.Domain))
        g.add((domain, RDFS.label, Literal(host)))
        g.add((domain, KS.partOfService, service))
        g.add((domain, KS.hasCategory, uri("category", label.category)))
        g.add((service, RDF.type, KS.Service))
        g.add((service, RDFS.label, Literal(label.service)))
        if label.company != "Unknown":  # don't lump all unknown owners into one company
            g.add((service, KS.ownedBy, company))
            g.add((company, RDF.type, KS.Company))
            g.add((company, RDFS.label, Literal(label.company)))

    for i, q in enumerate(queries):
        device, query, domain = (
            uri("device", q.record.device_id),
            URIRef(f"{DATA}query/{i}"),
            uri("domain", q.qname),
        )
        g.add((device, RDF.type, KS.Device))
        g.add((device, RDFS.label, Literal(q.record.device_id)))
        g.add((device, KS.madeQuery, query))
        g.add((query, RDF.type, KS.Query))
        g.add((query, KS.forDomain, domain))
        g.add((query, KS.atTime, Literal(q.record.timestamp.isoformat(), datatype=XSD.dateTime)))
        if q.on_blocklist:
            g.add((query, KS.onBlocklist, Literal(True)))
        if q.qname not in labels:  # domain seen but not classified yet
            g.add((domain, RDF.type, KS.Domain))
            g.add((domain, RDFS.label, Literal(q.qname)))
    return g
