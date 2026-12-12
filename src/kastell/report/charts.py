"""Activity chart per device: queries per 15-minute slot, stacked by category.

Colours follow the category, not its rank: the 5 most common categories of the whole
report get fixed colours, everything else is grey "other". So "video" is the same blue
in every device's chart. The palette is colour-blind checked (adjacent pairs).
"""

import base64
import io
from collections import Counter
from datetime import datetime, timedelta

import matplotlib

matplotlib.use("Agg")  # draw to files, no window (works on servers and in CI)
import matplotlib.pyplot as plt  # noqa: E402

PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
OTHER = "#b4b4b4"
SLOT = timedelta(minutes=15)


def category_colors(top_categories: list[str]) -> dict[str, str]:
    # The real category "other" joins the grey "other" group instead of taking a colour:
    # otherwise the chart would show two "other" entries.
    named = [c for c in top_categories if c != "other"]
    return dict(zip(named[: len(PALETTE)], PALETTE, strict=False))


def chart_series(colors: dict[str, str]) -> list[str]:
    """Coloured categories first, then one grey "other" for everything else."""
    return [c for c in colors if c != "other"] + ["other"]


def _slot(t: datetime, start: datetime) -> datetime:
    return start + SLOT * int((t - start) / SLOT)


def activity_png(
    times_and_categories: list[tuple[datetime, str]],
    colors: dict[str, str],
    start: datetime,
    end: datetime,
) -> str:
    """Return the chart as a base64 PNG, ready for <img src="data:image/png;base64,...">."""
    start = start.replace(minute=start.minute - start.minute % 15, second=0, microsecond=0)
    slots = []
    t = start
    while t <= end:
        slots.append(t)
        t += SLOT
    series = chart_series(colors)
    counts = {s: Counter() for s in series}
    for when, category in times_and_categories:
        counts[category if category in series else "other"][_slot(when, start)] += 1

    fig, ax = plt.subplots(figsize=(7, 2.6), dpi=150)
    x = range(len(slots))
    bottom = [0] * len(slots)
    for name in series:
        values = [counts[name][s] for s in slots]
        if not any(values):
            continue
        ax.bar(
            x,
            values,
            bottom=bottom,
            width=0.8,
            color=colors.get(name, OTHER),
            edgecolor="white",
            linewidth=1,  # thin white gap between stacked segments
            label=name.replace("_", " "),
        )
        bottom = [b + v for b, v in zip(bottom, values, strict=True)]

    ax.set_xticks(list(x), [s.strftime("%H:%M") for s in slots], fontsize=7)
    ax.tick_params(axis="y", labelsize=7, colors="#666666")
    ax.tick_params(axis="x", colors="#666666")
    ax.set_ylabel("queries / 15 min", fontsize=7, color="#666666")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#cccccc")
    ax.grid(axis="y", color="#eeeeee", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.legend(fontsize=7, frameon=False, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()
