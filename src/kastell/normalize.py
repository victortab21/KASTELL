"""Turn raw DNS names into something we can analyse.

Two jobs:
1. Group: "i.ytimg.com" and "www.ytimg.com" are the same site. We keep the
   *registrable domain* ("ytimg.com"): the part someone actually buys from a registrar.
   Finding it is not "take the last two labels": for "bbc.co.uk" it is three labels.
   tldextract knows every public suffix (.com, .co.uk, .github.io...) thanks to the
   Public Suffix List maintained by Mozilla.
2. Filter noise: technical lookups that say nothing about what a person is doing
   (reverse DNS, time sync, "am I online?" checks, local network names).
"""

from dataclasses import dataclass

import tldextract

from kastell.storage import DnsRecord, clean_qname

# suffix_list_urls=() -> use the copy of the Public Suffix List bundled with tldextract
# instead of downloading it: works offline and gives the same result every run.
_extract = tldextract.TLDExtract(suffix_list_urls=())

# Queries whose name ends with one of these are noise.
NOISE_SUFFIXES = (
    ".arpa",  # reverse DNS lookups (IP -> name)
    "ntp.org",  # time synchronisation
    "time.windows.com",
    "time.apple.com",
    "connectivitycheck.gstatic.com",  # Android "do I have Internet?"
    "captive.apple.com",  # Apple "do I have Internet?"
    "msftconnecttest.com",  # Windows "do I have Internet?"
    # TODO(victor): add ".local" here (names of devices on your own network, e.g. a
    # printer). Then remove the @pytest.mark.skip line in tests/test_normalize.py.
)


def registrable_domain(qname: str) -> str:
    """ "i.ytimg.com" -> "ytimg.com". Names without a public suffix are returned as is."""
    domain = _extract(qname).top_domain_under_public_suffix
    return domain or qname


def is_noise(qname: str) -> bool:
    name = qname.lower().rstrip(".")
    if "." not in name:  # single-label names like "wpad" or "router"
        return True
    for suffix in NOISE_SUFFIXES:
        suffix = suffix.lstrip(".")
        # match the name itself or any subdomain of it ("pool.ntp.org" ends with ".ntp.org")
        if name == suffix or name.endswith("." + suffix):
            return True
    return False


@dataclass
class NormalizedQuery:
    record: DnsRecord
    qname: str  # cleaned host name, e.g. "i.ytimg.com" (what the LLM classifies)
    domain: str  # registrable domain, e.g. "ytimg.com" (used to group)
    on_blocklist: bool


def normalize(records: list[DnsRecord], blocklist: set[str]) -> list[NormalizedQuery]:
    """Drop noise, add the registrable domain and the blocklist flag."""
    from kastell.classify.blocklist import is_listed  # local import avoids a cycle

    return [
        NormalizedQuery(
            r, clean_qname(r.qname), registrable_domain(r.qname), is_listed(r.qname, blocklist)
        )
        for r in records
        if not is_noise(r.qname)
    ]
