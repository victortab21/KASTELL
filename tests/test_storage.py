from datetime import UTC, datetime, timedelta

from kastell import storage
from kastell.storage import DnsRecord

NOW = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)


def make(days_ago: int, source: str = "forwarder", qname: str = "Example.COM.") -> DnsRecord:
    return DnsRecord(NOW - timedelta(days=days_ago), "dev-x", qname, "A", source, ["192.0.2.1"])


def test_insert_and_fetch_roundtrip(tmp_path):
    conn = storage.connect(tmp_path / "t.sqlite")
    storage.insert_records(conn, [make(0)])
    [rec] = storage.fetch_records(conn)
    assert rec.qname == "example.com"  # normalised: lower case, no trailing dot
    assert rec.response_ips == ["192.0.2.1"]
    assert rec.timestamp == NOW


def test_retention_deletes_old_captures_but_keeps_synthetic(tmp_path):
    conn = storage.connect(tmp_path / "t.sqlite")
    storage.insert_records(conn, [make(1), make(10), make(10, source="synthetic")])
    deleted = storage.delete_older_than(conn, days=7, now=NOW)
    assert deleted == 1
    assert len(storage.fetch_records(conn)) == 2


def test_delete_all(tmp_path):
    conn = storage.connect(tmp_path / "t.sqlite")
    storage.insert_records(conn, [make(0), make(1)])
    assert storage.delete_all(conn) == 2
    assert storage.fetch_records(conn) == []


def test_json_roundtrip():
    rec = make(0)
    assert DnsRecord.from_json(rec.to_json()) == rec
