"""SQLite storage for normalised DNS records.

Every capture source (DNS forwarder, .pcap import, synthetic JSONL) produces the same
`DnsRecord`, so the rest of the pipeline never needs to know where data came from.
"""

import json
import sqlite3
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS dns_queries (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp    TEXT NOT NULL,   -- ISO 8601, UTC
    device_id    TEXT NOT NULL,   -- pseudonym, never a raw IP or MAC
    qname        TEXT NOT NULL,   -- queried domain, lower case, no trailing dot
    qtype        TEXT NOT NULL,   -- A, AAAA, HTTPS, ...
    response_ips TEXT NOT NULL,   -- JSON list of answer IPs (public server addresses)
    source       TEXT NOT NULL    -- forwarder | pcap | synthetic
);
CREATE INDEX IF NOT EXISTS idx_queries_time ON dns_queries(timestamp);
"""


@dataclass
class DnsRecord:
    timestamp: datetime
    device_id: str
    qname: str
    qtype: str
    source: str
    response_ips: list[str] = field(default_factory=list)

    def to_json(self) -> str:
        data = asdict(self)
        data["timestamp"] = self.timestamp.isoformat()
        return json.dumps(data)

    @classmethod
    def from_json(cls, line: str) -> "DnsRecord":
        data = json.loads(line)
        data["timestamp"] = datetime.fromisoformat(data["timestamp"])
        return cls(**data)


def clean_qname(qname: str) -> str:
    """DNS names come as "WWW.Example.com." -> store "www.example.com"."""
    return qname.strip().rstrip(".").lower()


def connect(db_path: str | Path) -> sqlite3.Connection:
    """Open (and create if needed) the database."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: the DNS forwarder writes from worker threads.
    # Writers protect the connection with a lock (see capture/dns_forwarder.py).
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.executescript(SCHEMA)
    return conn


def insert_records(conn: sqlite3.Connection, records: list[DnsRecord]) -> int:
    rows = [
        (
            r.timestamp.astimezone(UTC).isoformat(),
            r.device_id,
            clean_qname(r.qname),
            r.qtype,
            json.dumps(r.response_ips),
            r.source,
        )
        for r in records
    ]
    conn.executemany(
        "INSERT INTO dns_queries (timestamp, device_id, qname, qtype, response_ips, source)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    return len(rows)


def fetch_records(conn: sqlite3.Connection) -> list[DnsRecord]:
    cursor = conn.execute(
        "SELECT timestamp, device_id, qname, qtype, response_ips, source"
        " FROM dns_queries ORDER BY timestamp"
    )
    return [
        DnsRecord(
            timestamp=datetime.fromisoformat(ts),
            device_id=device,
            qname=qname,
            qtype=qtype,
            response_ips=json.loads(ips),
            source=source,
        )
        for ts, device, qname, qtype, ips, source in cursor
    ]


def delete_older_than(conn: sqlite3.Connection, days: int, now: datetime | None = None) -> int:
    """Retention policy: drop captured records older than `days`.

    Synthetic records are kept: they are fake data with fixed dates, used by the demo.
    """
    now = now or datetime.now(UTC)
    cutoff = (now - timedelta(days=days)).isoformat()
    cursor = conn.execute(
        "DELETE FROM dns_queries WHERE timestamp < ? AND source != 'synthetic'", (cutoff,)
    )
    conn.commit()
    return cursor.rowcount


def delete_all(conn: sqlite3.Connection) -> int:
    cursor = conn.execute("DELETE FROM dns_queries")
    conn.commit()
    return cursor.rowcount
