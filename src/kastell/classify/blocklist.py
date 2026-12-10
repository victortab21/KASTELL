"""Known ad/tracking domains from a public blocklist, checked before asking the LLM.

The list is a "hosts" file (StevenBlack/hosts, MIT licence): one line per blocked host,
e.g. "0.0.0.0 ads.example.com". If a query or any of its parent domains is on the list,
we already know it is ads/tracking without spending an LLM call.
"""

from pathlib import Path

BLOCKLIST_URL = "https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts"


def parse_hosts(text: str) -> set[str]:
    domains = set()
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()  # drop comments
        parts = line.split()
        if len(parts) >= 2 and parts[0] in ("0.0.0.0", "127.0.0.1"):
            host = parts[1].lower()
            if host not in ("0.0.0.0", "localhost", "localhost.localdomain", "local"):
                domains.add(host)
    return domains


def load_blocklist(path: str | Path) -> set[str]:
    return parse_hosts(Path(path).read_text(encoding="utf-8"))


def is_listed(qname: str, blocklist: set[str]) -> bool:
    """True if qname or a parent domain is listed.

    "googleads.g.doubleclick.net" is checked as itself, then "g.doubleclick.net",
    then "doubleclick.net". We stop before the bare suffix ("net").
    """
    labels = qname.lower().rstrip(".").split(".")
    return any(".".join(labels[i:]) in blocklist for i in range(len(labels) - 1))
