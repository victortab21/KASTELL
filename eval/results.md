# Evaluation results

Hand labels: `eval/labels.csv` (one category per domain, from `src/kastell/classify/categories.py`).
Produced with `kastell eval run --save`. Each run appends its rows below.

- **Category accuracy**: share of labelled domains whose category matches the hand label.
- **Tracker precision**: of the domains flagged as ads/tracking, how many really are.
- **Tracker recall**: of the real ads/tracking domains, how many were flagged.

| Method | Labelled domains | Category accuracy | Tracker precision | Tracker recall | F1 |
| --- | --- | --- | --- | --- | --- |
| Blocklist only | 156 | n/a | 77% | 95% | 0.85 |
| LLM (gemini-3.1-flash-lite) | 156 | 88% | 91% | 100% | 0.95 |
| Blocklist + LLM (gemini-3.1-flash-lite) | 156 | 86% | 78% | 100% | 0.88 |

Run of 2026-12-12 with the full StevenBlack hosts list: 4 LLM calls, 0 unclassified domains.
The labels were drafted by Claude (a different model from the one evaluated) and reviewed
by hand by Víctor; 156 domains is a small set, so read the numbers as indicative.

**What it shows:** the LLM alone beats the blocklist on trackers (precision 91% vs 77%,
without missing any). Blocklist + LLM is worse than the LLM alone because domains on the
blocklist skip the LLM and keep the blocklist's mistakes: the hosts list also blocks
telemetry and some CDN domains, which the hand labels do not count as ads/tracking.
