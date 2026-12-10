import pytest

from kastell.normalize import is_noise, normalize, registrable_domain
from kastell.storage import DnsRecord


@pytest.mark.parametrize(
    ("qname", "expected"),
    [
        ("i.ytimg.com", "ytimg.com"),
        ("www.bbc.co.uk", "bbc.co.uk"),  # public suffix with two labels
        ("googleads.g.doubleclick.net", "doubleclick.net"),
        ("github.com", "github.com"),
    ],
)
def test_registrable_domain(qname, expected):
    assert registrable_domain(qname) == expected


@pytest.mark.parametrize(
    "qname",
    ["1.0.0.10.in-addr.arpa", "pool.ntp.org", "time.windows.com", "captive.apple.com", "wpad"],
)
def test_noise(qname):
    assert is_noise(qname)


@pytest.mark.parametrize("qname", ["www.netflix.com", "github.com", "notntp.org"])
def test_not_noise(qname):
    assert not is_noise(qname)


@pytest.mark.skip(reason="TODO(victor): add '.local' to NOISE_SUFFIXES, then delete this line")
def test_local_names_are_noise():
    assert is_noise("printer.local")


def test_normalize_drops_noise_and_flags_blocklist():
    from datetime import UTC, datetime

    t = datetime(2026, 1, 1, tzinfo=UTC)
    records = [
        DnsRecord(t, "dev-a", "googleads.g.doubleclick.net", "A", "synthetic"),
        DnsRecord(t, "dev-a", "pool.ntp.org", "A", "synthetic"),
        DnsRecord(t, "dev-a", "www.netflix.com", "A", "synthetic"),
    ]
    out = normalize(records, blocklist={"doubleclick.net"})
    assert [(q.domain, q.on_blocklist) for q in out] == [
        ("doubleclick.net", True),
        ("netflix.com", False),
    ]
