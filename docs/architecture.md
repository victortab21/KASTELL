# Architecture

```mermaid
flowchart LR
  subgraph Capture
    F[DNS forwarder<br/>opt-in devices] --> DB
    P[.pcap import] --> DB
    S[Synthetic JSONL] --> DB
  end
  DB[(SQLite<br/>pseudonymised queries)] --> N[Normalise<br/>noise filter, registrable domain]
  N --> C{Classify host names}
  C -->|1. cache| L[(Label cache)]
  C -->|2. LLM, batches of 50,<br/>blocklist as a hint,<br/>JSON validated| L
  N --> G[RDF graph<br/>rdflib]
  L --> G
  G --> Q[kastell ask<br/>question → SPARQL → answer]
  G --> A[kastell informe<br/>LLM analyst explores the graph]
  G --> R[kastell report<br/>static HTML]
  A --> R
  L --> E[kastell eval<br/>vs hand labels]
```

## Data flow

| Step | Module | Input → output |
| --- | --- | --- |
| Capture | `capture/dns_forwarder.py`, `capture/pcap_import.py` | DNS packets → `DnsRecord` (device IP replaced by HMAC pseudonym) |
| Store | `storage.py` | `DnsRecord` → SQLite `dns_queries`, retention 7 days |
| Normalise | `normalize.py` | drop noise, add registrable domain and blocklist flag |
| Classify | `classify/` | host name → `{service, company, category, confidence}`, cached |
| Graph | `graph/build.py` | queries + labels → RDF (see `ontology.md`) |
| Ask | `graph/nl_query.py` | question → SPARQL (read-only check) → result → answer |
| Analyst | `graph/analyst.py` | graph → several LLM-chosen SPARQL queries → findings |
| Report | `report/` | stats + charts + findings → one HTML file |
| Evaluate | `evaluate.py` | labels vs `eval/labels.csv` → accuracy, tracker precision/recall |

## What leaves the machine

Only when an LLM is enabled, and only: host names (classification), the ontology and
SPARQL results with pseudonymous device ids (questions, analyst), aggregated counts
(summaries). Never IP or MAC addresses. Set `LLM_ENABLED=false` to keep everything local.
