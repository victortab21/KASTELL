"""Privacy helpers: pseudonymisation of device identifiers.

Device IPs and MACs are replaced by an HMAC-SHA256 of the identifier, keyed with a
secret that only lives in the local `.env`. Properties:

* Stable: the same device always gets the same id, so we can group its queries.
* Not reversible without the key: a plain SHA-256 of an IP could be brute-forced
  (there are only ~4 billion IPv4 addresses), an HMAC with a secret key cannot.
"""

import hashlib
import hmac


def pseudonymize(identifier: str, key: str) -> str:
    """Return a stable, non-reversible device id such as "dev-3f9a1c0b7e2d"."""
    if not key:
        raise ValueError("KASTELL_HMAC_KEY is empty: set it in your .env before capturing.")
    digest = hmac.new(key.encode(), identifier.encode(), hashlib.sha256).hexdigest()
    return f"dev-{digest[:12]}"
