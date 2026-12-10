"""Generate the synthetic dataset used by the demo, the tests and the README.

No real data: devices are invented, timestamps are on a fixed fake date and answer
IPs come from the documentation ranges reserved by RFC 5737 / RFC 3849.
The output is deterministic (fixed random seed), so re-running gives the same file.

Usage:  python scripts/make_synthetic.py  [--out examples/sample_capture.jsonl]
"""

import argparse
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

from kastell.storage import DnsRecord

START = datetime(2026, 1, 15, 19, 0, tzinfo=UTC)
DURATION = timedelta(hours=2)

# Domains grouped by what kind of traffic they represent.
DOMAINS = {
    "video": [
        "www.netflix.com",
        "nflxvideo.net",
        "www.youtube.com",
        "i.ytimg.com",
        "googlevideo.com",
        "www.twitch.tv",
        "video.twimg.com",
    ],
    "social": [
        "www.instagram.com",
        "scontent.cdninstagram.com",
        "www.tiktok.com",
        "www.reddit.com",
        "x.com",
        "www.facebook.com",
    ],
    "messaging": ["web.whatsapp.com", "g.whatsapp.net", "discord.com", "telegram.org"],
    "work": [
        "github.com",
        "api.github.com",
        "pypi.org",
        "stackoverflow.com",
        "outlook.office365.com",
        "teams.microsoft.com",
        "moodle.upm.es",
    ],
    "ads_tracking": [
        "doubleclick.net",
        "googleads.g.doubleclick.net",
        "www.google-analytics.com",
        "connect.facebook.net",
        "app-measurement.com",
        "ads.tiktok.com",
        "bat.bing.com",
        "sb.scorecardresearch.com",
    ],
    "telemetry": [
        "v10.events.data.microsoft.com",
        "settings-win.data.microsoft.com",
        "samsungacr.com",
        "log-config.samsungacr.com",
        "metrics.icloud.com",
    ],
    "updates": [
        "windowsupdate.com",
        "dl.delivery.mp.microsoft.com",
        "swcdn.apple.com",
        "osb.samsungqlink.com",
    ],
    "noise": [
        "time.windows.com",
        "pool.ntp.org",
        "1.0.0.10.in-addr.arpa",
        "connectivitycheck.gstatic.com",
        "captive.apple.com",
    ],
}

# Each invented device has a weight per category: higher weight = more queries.
DEVICES = {
    "dev-laptop00a": {
        "work": 6,
        "video": 2,
        "messaging": 2,
        "ads_tracking": 2,
        "telemetry": 2,
        "updates": 1,
        "noise": 1,
    },
    "dev-phone000b": {
        "social": 6,
        "messaging": 4,
        "video": 3,
        "ads_tracking": 4,
        "telemetry": 1,
        "noise": 1,
    },
    "dev-smarttv0c": {"video": 8, "telemetry": 5, "ads_tracking": 3, "updates": 1, "noise": 1},
    # TODO(victor): add a fourth device here, e.g. a games console called "dev-console0d".
    # 1. Add a "gaming" list to DOMAINS above (e.g. "store.steampowered.com", "xboxlive.com",
    #    "epicgames.com", "playstation.net").
    # 2. Add a line like the ones above with weights for "gaming", "video", "updates"...
    # 3. Run `python scripts/make_synthetic.py` and check the new device shows up in
    #    examples/sample_capture.jsonl. Then run `pytest`.
}

QUERIES_PER_DEVICE = 600


def fake_ip(rng: random.Random, qtype: str) -> str:
    if qtype == "AAAA":
        return f"2001:db8::{rng.randint(1, 0xFFFF):x}"
    prefix = rng.choice(["192.0.2", "198.51.100", "203.0.113"])
    return f"{prefix}.{rng.randint(1, 254)}"


def generate(seed: int = 42) -> list[DnsRecord]:
    rng = random.Random(seed)
    records = []
    for device_id, weights in DEVICES.items():
        categories = list(weights)
        for _ in range(QUERIES_PER_DEVICE):
            category = rng.choices(categories, weights=[weights[c] for c in categories])[0]
            qname = rng.choice(DOMAINS[category])
            qtype = rng.choices(["A", "AAAA", "HTTPS"], weights=[6, 3, 1])[0]
            offset = timedelta(seconds=rng.uniform(0, DURATION.total_seconds()))
            ips = (
                [] if qtype == "HTTPS" else [fake_ip(rng, qtype) for _ in range(rng.randint(1, 3))]
            )
            records.append(
                DnsRecord(
                    timestamp=START + offset,
                    device_id=device_id,
                    qname=qname,
                    qtype=qtype,
                    response_ips=ips,
                    source="synthetic",
                )
            )
    records.sort(key=lambda r: r.timestamp)
    return records


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="examples/sample_capture.jsonl")
    args = parser.parse_args()
    records = generate()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(r.to_json() + "\n" for r in records), encoding="utf-8")
    print(f"Wrote {len(records)} records for {len(DEVICES)} devices to {out}")
    print(f"Load them into the database with:  kastell capture import-jsonl {out}")


if __name__ == "__main__":
    main()
