"""Measure how good the classification is against labels written by hand.

Two questions, two metrics:

1. "Did it pick the right category?"  -> accuracy = correct / total.
2. "Did it catch the trackers?"       -> ads_tracking as a yes/no question:
     precision = of the domains flagged as trackers, how many really are
     recall    = of the real trackers, how many were flagged
   We compute (2) for the LLM and for the blocklist alone, to see what the LLM adds.
"""

import csv
from dataclasses import dataclass
from pathlib import Path

from kastell.classify.categories import CATEGORIES

TRACKING = "ads_tracking"


def load_labels(path: str | Path) -> dict[str, str]:
    """Read eval/labels.csv and return {domain: category} for the rows already filled in."""
    labels = {}
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            category = (row.get("category") or "").strip()
            if not category:
                continue  # not labelled yet
            if category not in CATEGORIES:
                raise ValueError(f"{row['domain']}: unknown category {category!r}")
            labels[row["domain"].strip().lower()] = category
    return labels


def accuracy(predicted: dict[str, str], gold: dict[str, str]) -> float:
    """Share of labelled domains whose predicted category matches. Missing = wrong."""
    if not gold:
        return 0.0
    return sum(predicted.get(d) == c for d, c in gold.items()) / len(gold)


@dataclass
class Detection:
    precision: float
    recall: float

    @property
    def f1(self) -> float:
        """Harmonic mean of precision and recall: one number that punishes a weak side."""
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0


def tracker_detection(flagged: set[str], gold: dict[str, str]) -> Detection:
    """How well a set of "this is a tracker" flags matches the hand labels."""
    real = {d for d, c in gold.items() if c == TRACKING}
    flagged = flagged & gold.keys()  # only judge domains that have a label
    true_positives = len(flagged & real)
    precision = true_positives / len(flagged) if flagged else 0.0
    recall = true_positives / len(real) if real else 0.0
    return Detection(precision, recall)


def results_row(name: str, n: int, acc: float | None, det: Detection) -> str:
    acc_txt = f"{acc:.0%}" if acc is not None else "n/a"
    return f"| {name} | {n} | {acc_txt} | {det.precision:.0%} | {det.recall:.0%} | {det.f1:.2f} |"


TABLE_HEADER = (
    "| Method | Labelled domains | Category accuracy | Tracker precision | Tracker recall | F1 |\n"
    "| --- | --- | --- | --- | --- | --- |"
)
