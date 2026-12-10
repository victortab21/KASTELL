"""Example SPARQL queries over the KASTELL graph. Also used as tests and as LLM examples."""

EXAMPLES = {
    "queries_per_device": """
SELECT ?device (COUNT(?q) AS ?queries) WHERE {
  ?d a ks:Device ; rdfs:label ?device ; ks:madeQuery ?q .
} GROUP BY ?device ORDER BY DESC(?queries)""",
    "trackers_per_device": """
SELECT ?device (COUNT(?q) AS ?tracking_queries) WHERE {
  ?d rdfs:label ?device ; ks:madeQuery ?q .
  ?q ks:forDomain ?dom .
  ?dom ks:hasCategory ?cat . ?cat rdfs:label "ads_tracking" .
} GROUP BY ?device ORDER BY DESC(?tracking_queries)""",
    "top_companies": """
SELECT ?company (COUNT(?q) AS ?queries) WHERE {
  ?q ks:forDomain ?dom .
  ?dom ks:partOfService ?s . ?s ks:ownedBy ?c . ?c rdfs:label ?company .
} GROUP BY ?company ORDER BY DESC(?queries) LIMIT 10""",
    "categories_per_device": """
SELECT ?device ?category (COUNT(?q) AS ?queries) WHERE {
  ?d rdfs:label ?device ; ks:madeQuery ?q .
  ?q ks:forDomain ?dom . ?dom ks:hasCategory ?cat . ?cat rdfs:label ?category .
} GROUP BY ?device ?category ORDER BY ?device DESC(?queries)""",
    "queries_per_hour": """
SELECT ?device ?hour (COUNT(?q) AS ?queries) WHERE {
  ?d rdfs:label ?device ; ks:madeQuery ?q .
  ?q ks:atTime ?t .
  BIND(HOURS(?t) AS ?hour)
} GROUP BY ?device ?hour ORDER BY ?device ?hour""",
    "unclassified_domains": """
SELECT ?domain WHERE {
  ?dom a ks:Domain ; rdfs:label ?domain .
  FILTER NOT EXISTS { ?dom ks:hasCategory ?c }
} ORDER BY ?domain""",
    # TODO(victor): write a query "tv_companies": which companies did the smart TV
    # (rdfs:label "dev-smarttv0c") contact? Return ?company, one row per company,
    # no duplicates (hint: SELECT DISTINCT). Copy the pattern of "top_companies" and add
    # the device part from "trackers_per_device". Then remove the skip in tests/test_graph.py.
}
