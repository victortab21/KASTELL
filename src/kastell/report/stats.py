"""Numbers behind the report, computed from normalised queries + domain labels."""

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from kastell.classify.models import DomainLabel
from kastell.normalize import NormalizedQuery

TRACKING = "ads_tracking"


def is_tracking(q: NormalizedQuery, labels: dict[str, DomainLabel]) -> bool:
    """A query counts as ads/tracking if the blocklist OR the classification says so."""
    label = labels.get(q.qname)
    return q.on_blocklist or (label is not None and label.category == TRACKING)


@dataclass
class DeviceStats:
    device: str
    queries: int = 0
    tracking: int = 0
    categories: Counter = field(default_factory=Counter)
    companies: Counter = field(default_factory=Counter)
    # who receives data: tracking companies, or the domain when the owner is unknown
    data_receivers: Counter = field(default_factory=Counter)
    times: list[datetime] = field(default_factory=list)

    @property
    def tracking_share(self) -> float:
        return self.tracking / self.queries if self.queries else 0.0


@dataclass
class ReportStats:
    queries: int
    domains: int
    devices: list[DeviceStats]
    tracking: int
    start: datetime
    end: datetime

    @property
    def tracking_share(self) -> float:
        return self.tracking / self.queries if self.queries else 0.0


def compute(queries: list[NormalizedQuery], labels: dict[str, DomainLabel]) -> ReportStats:
    per_device: dict[str, DeviceStats] = {}
    for q in queries:
        dev = per_device.setdefault(q.record.device_id, DeviceStats(q.record.device_id))
        label = labels.get(q.qname)
        dev.queries += 1
        dev.times.append(q.record.timestamp)
        dev.categories[label.category if label else "unclassified"] += 1
        if label and label.company != "Unknown":
            dev.companies[label.company] += 1
        if is_tracking(q, labels):
            dev.tracking += 1
            known = label and label.company != "Unknown"
            dev.data_receivers[label.company if known else f"{q.domain} *"] += 1

    times = [q.record.timestamp for q in queries]
    return ReportStats(
        queries=len(queries),
        domains=len({q.qname for q in queries}),
        devices=sorted(per_device.values(), key=lambda d: d.device),
        tracking=sum(d.tracking for d in per_device.values()),
        start=min(times),
        end=max(times),
    )


def template_summary(dev: DeviceStats) -> str:
    """Plain-language summary without an LLM (used offline and as the LLM's fallback)."""
    top = [c for c, _ in dev.categories.most_common(2)]
    parts = " and ".join(
        f"{c.replace('_', ' ')} ({dev.categories[c] / dev.queries:.0%})" for c in top
    )
    first, last = min(dev.times), max(dev.times)
    return (
        f"From {first:%H:%M} to {last:%H:%M} UTC, {dev.device} mostly used {parts}. "
        f"{dev.tracking_share:.0%} of its queries went to advertising or tracking domains."
    )
