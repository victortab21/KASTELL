# Evaluation results

Hand labels: `eval/labels.csv` (one category per domain, from `src/kastell/classify/categories.py`).
Produced with `kastell eval run --save`. Each run appends its rows below.

- **Category accuracy**: share of labelled domains whose category matches the hand label.
- **Tracker precision**: of the domains flagged as ads/tracking, how many really are.
- **Tracker recall**: of the real ads/tracking domains, how many were flagged.

| Method | Labelled domains | Category accuracy | Tracker precision | Tracker recall | F1 |
| --- | --- | --- | --- | --- | --- |
