"""Static HTML report: one file, charts embedded, opens in any browser without a server."""

import html
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from string import Template

from pydantic import BaseModel

from kastell.classify.models import DomainLabel
from kastell.normalize import NormalizedQuery
from kastell.report import charts
from kastell.report.stats import DeviceStats, compute, template_summary

TEMPLATE = Path(__file__).parent / "templates" / "report.html"


class SummaryReply(BaseModel):
    summary: str


def llm_summary(dev: DeviceStats, client) -> str:
    """Ask the LLM for a 2-sentence summary. It only sees aggregated numbers."""
    facts = {
        "device": dev.device,
        "period_utc": f"{min(dev.times):%H:%M}-{max(dev.times):%H:%M}",
        "queries": dev.queries,
        "top_categories_pct": {
            c: round(100 * n / dev.queries) for c, n in dev.categories.most_common(5)
        },
        "top_companies": [c for c, _ in dev.companies.most_common(5)],
        "ads_tracking_pct": round(100 * dev.tracking_share),
    }
    raw = client.chat(
        [
            {
                "role": "system",
                "content": "Summarise a device's network activity for a household report in"
                " two plain English sentences, using only the facts given. Mention the time"
                ' range and the ads/tracking share. Answer with JSON: {"summary": "..."}.',
            },
            {"role": "user", "content": str(facts)},
        ],
        schema=SummaryReply,
    )
    return SummaryReply.model_validate_json(raw).summary


def _table(rows: list[tuple[str, int]], total: int, header: str) -> str:
    body = "".join(
        f"<tr><td>{html.escape(name)}</td><td class='num'>{n}</td>"
        f"<td class='num'>{n / total:.0%}</td></tr>"
        for name, n in rows
    )
    return f"<table><tr><th>{header}</th><th>Queries</th><th>%</th></tr>{body}</table>"


def build_report(
    queries: list[NormalizedQuery],
    labels: dict[str, DomainLabel],
    out: Path,
    client=None,
) -> Path:
    stats = compute(queries, labels)

    totals = Counter()
    for dev in stats.devices:
        totals.update(dev.categories)
    colors = charts.category_colors([c for c, _ in totals.most_common()])

    sections, receivers = [], []
    for dev in stats.devices:
        summary = template_summary(dev)
        if client is not None:
            try:
                summary = llm_summary(dev, client)
            except Exception:  # an LLM hiccup must not break the report
                pass
        times = [
            (q.record.timestamp, labels[q.qname].category if q.qname in labels else "")
            for q in queries
            if q.record.device_id == dev.device
        ]
        png = charts.activity_png(times, colors, stats.start, stats.end)
        name = html.escape(dev.device)
        sections.append(
            f"<section class='device'><h2>{name}</h2>"
            f"<p class='summary'>{html.escape(summary)}</p>"
            f"<img alt='Queries per 15 minutes for {name}, by category' "
            f"src='data:image/png;base64,{png}'>"
            "<div class='cols'>"
            f"<div><h3>Top categories</h3>"
            f"{_table(dev.categories.most_common(10), dev.queries, 'Category')}</div>"
            f"<div><h3>Top companies</h3>"
            f"{_table(dev.companies.most_common(10), dev.queries, 'Company')}</div>"
            "</div></section>"
        )
        receivers.append(
            f"<div><h3>{name} &middot; {dev.tracking_share:.0%} of queries</h3>"
            f"{_table(dev.data_receivers.most_common(10), dev.queries, 'Receiver')}</div>"
        )

    page = Template(TEMPLATE.read_text(encoding="utf-8")).substitute(
        period=f"{stats.start:%Y-%m-%d %H:%M} to {stats.end:%H:%M} UTC",
        generated=datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        summary_source="LLM" if client is not None else "template (no LLM)",
        queries=stats.queries,
        domains=stats.domains,
        devices=len(stats.devices),
        tracking=f"{stats.tracking_share:.0%}",
        receivers="<div class='cols3'>" + "".join(receivers) + "</div>",
        device_sections="".join(sections),
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return out
