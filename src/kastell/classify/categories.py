"""The closed list of categories the LLM may use.

A closed list (instead of letting the LLM invent labels) makes the results comparable
across runs and models, and lets us measure accuracy against hand-made labels.
"""

CATEGORIES: dict[str, str] = {
    "video_streaming": "Video platforms and their video CDNs (Netflix, YouTube, Twitch)",
    "music_audio": "Music and podcasts (Spotify, Apple Music)",
    "social_media": "Social networks (Instagram, TikTok, X, Reddit, Facebook)",
    "messaging": "Chat and calls (WhatsApp, Telegram, Discord)",
    "gaming": "Game stores, consoles and online games",
    "work_dev": "Work and software development (GitHub, Office 365, Teams, PyPI)",
    "cloud_storage": "File sync and cloud storage (Dropbox, iCloud Drive, OneDrive)",
    "shopping": "Online shops and payments",
    "news_info": "News, search engines, encyclopedias",
    "ads_tracking": "Advertising, analytics and tracking",
    "os_telemetry": "Operating system or device telemetry and diagnostics",
    "updates": "Software and firmware updates",
    "infrastructure": "Generic CDNs, DNS, certificates, connectivity checks",
    # TODO(victor): add an "education" category for universities and online courses:
    #   1. Add a line here like the others: "education": "Universities, ...",
    #   2. In examples/domain_labels.jsonl, change moodle.upm.es from "work_dev" to "education".
    #   3. Run `pytest`. The LLM will see the new category automatically (see prompts.py).
    "other": "Anything that does not fit the categories above",
}
