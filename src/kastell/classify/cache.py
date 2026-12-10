"""SQLite cache of domain labels: every domain is classified only once.

The `source` column says where a label came from: "llm", "blocklist" or "manual".
"""

import sqlite3
from pathlib import Path

from kastell.classify.models import DomainLabel

SCHEMA = """
CREATE TABLE IF NOT EXISTS domain_labels (
    domain     TEXT PRIMARY KEY,
    service    TEXT NOT NULL,
    company    TEXT NOT NULL,
    category   TEXT NOT NULL,
    confidence REAL NOT NULL,
    source     TEXT NOT NULL,
    model      TEXT NOT NULL DEFAULT ''
);
"""


class LabelCache:
    def __init__(self, db_path: str | Path):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.executescript(SCHEMA)

    def get(self, domains: list[str]) -> dict[str, DomainLabel]:
        found = {}
        for domain in domains:
            row = self.conn.execute(
                "SELECT domain, service, company, category, confidence"
                " FROM domain_labels WHERE domain = ?",
                (domain,),
            ).fetchone()
            if row:
                found[domain] = DomainLabel(
                    domain=row[0],
                    service=row[1],
                    company=row[2],
                    category=row[3],
                    confidence=row[4],
                )
        return found

    def put(self, labels: list[DomainLabel], source: str, model: str = "") -> None:
        self.conn.executemany(
            "INSERT OR REPLACE INTO domain_labels VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (lb.domain, lb.service, lb.company, lb.category, lb.confidence, source, model)
                for lb in labels
            ],
        )
        self.conn.commit()

    def all(self) -> list[tuple[DomainLabel, str]]:
        rows = self.conn.execute(
            "SELECT domain, service, company, category, confidence, source"
            " FROM domain_labels ORDER BY domain"
        )
        return [
            (DomainLabel(domain=d, service=s, company=c, category=cat, confidence=conf), src)
            for d, s, c, cat, conf, src in rows
        ]
