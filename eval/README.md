# How to label `labels.csv`

1. Open `labels.csv` in Excel, LibreOffice or VS Code.
2. For each row, write ONE category in the `category` column. Valid values:
   `video_streaming`, `music_audio`, `social_media`, `messaging`, `gaming`, `work_dev`,
   `cloud_storage`, `shopping`, `news_info`, `ads_tracking`, `os_telemetry`, `updates`,
   `infrastructure`, `other` (see `src/kastell/classify/categories.py`).
3. Not sure? Search the domain on the web, then write why in `notes`.
4. Label **without** looking at the LLM's answer, or the evaluation is biased.
5. Rows you leave empty are skipped, so you can label a few at a time.
6. Run `kastell eval run` (or `kastell eval run --no-llm` for the blocklist only).

## How the current labels were made

The first version of `labels.csv` was drafted by Claude (a different model from the one
being evaluated) and then reviewed and corrected by hand by Víctor. Rows marked in
`notes` are the borderline ones. Universities and online courses are labelled `other`
until the `education` category exists (see the TODO in `categories.py`).
