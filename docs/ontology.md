# KASTELL ontology

Namespace: `ks: <https://github.com/victortab21/KASTELL/ontology#>`
Instances live under `https://github.com/victortab21/KASTELL/data/<kind>/<name>`.

```mermaid
graph LR
  Device -- madeQuery --> Query
  Query -- forDomain --> Domain
  Query -- atTime --> T["xsd:dateTime"]
  Domain -- partOfService --> Service
  Domain -- hasCategory --> Category
  Service -- ownedBy --> Company
```

## Classes

| Class | Meaning | Example |
| --- | --- | --- |
| `ks:Device` | A participating device, by pseudonym | `dev-phone000b` |
| `ks:Query` | One DNS lookup made by a device | query #42 at 19:03 |
| `ks:Domain` | A host name that was looked up | `i.ytimg.com` |
| `ks:Service` | The product a domain belongs to | YouTube |
| `ks:Company` | The owner of a service | Google |
| `ks:Category` | One of the closed categories | `video_streaming` |

## Properties

| Property | From | To |
| --- | --- | --- |
| `ks:madeQuery` | Device | Query |
| `ks:forDomain` | Query | Domain |
| `ks:atTime` | Query | `xsd:dateTime` (UTC) |
| `ks:partOfService` | Domain | Service |
| `ks:ownedBy` | Service | Company |
| `ks:hasCategory` | Domain | Category |
| `ks:onBlocklist` | Query | `true` if the host is on the tracker blocklist |

Every node also has an `rdfs:label` with its human-readable name, which is what SPARQL
queries usually filter on (`?d rdfs:label "dev-smarttv0c"`).

## Design notes

- **Domain = full host name.** `teams.microsoft.com` (work) and
  `v10.events.data.microsoft.com` (telemetry) are different domains of the same company.
- **Unknown owners are left out.** Domains labelled only by the blocklist have no
  `ownedBy`, instead of all pointing to one fake "Unknown" company.
- **Queries are nodes**, not just counts, so time-based questions ("what did the TV do
  between 19:00 and 20:00?") are plain SPARQL filters on `ks:atTime`.

## Example queries

See `src/kastell/graph/examples.py`, or run `kastell graph query --list`.
