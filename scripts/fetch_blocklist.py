"""Download the StevenBlack ad/tracking hosts list.

Usage:
  python scripts/fetch_blocklist.py                 # full list -> data/blocklist.txt
  python scripts/fetch_blocklist.py --sample        # only entries needed by the synthetic
                                                    # dataset -> examples/blocklist_sample.txt

The sample is committed so that the demo and the tests work offline.
"""

import argparse
import urllib.request
from pathlib import Path

from kastell.classify.blocklist import BLOCKLIST_URL, is_listed, parse_hosts
from kastell.storage import DnsRecord


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", action="store_true")
    args = parser.parse_args()

    with urllib.request.urlopen(BLOCKLIST_URL, timeout=30) as resp:
        text = resp.read().decode("utf-8")
    domains = parse_hosts(text)
    print(f"Downloaded {len(domains)} blocked hosts from {BLOCKLIST_URL}")

    if args.sample:
        lines = Path("examples/sample_capture.jsonl").read_text(encoding="utf-8").splitlines()
        qnames = {DnsRecord.from_json(line).qname for line in lines if line.strip()}
        # keep the list entries that match a synthetic query (the entry or its parents)
        keep = {d for d in domains if any(q == d or q.endswith("." + d) for q in qnames)}
        out = Path("examples/blocklist_sample.txt")
        header = f"# Subset of {BLOCKLIST_URL} (MIT licence) used by the synthetic demo.\n"
        out.write_text(header + "".join(f"0.0.0.0 {d}\n" for d in sorted(keep)), encoding="utf-8")
        print(f"Wrote {len(keep)} entries to {out}")
        assert all(is_listed(d, keep) for d in keep)
    else:
        out = Path("data/blocklist.txt")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"Saved to {out}")


if __name__ == "__main__":
    main()
