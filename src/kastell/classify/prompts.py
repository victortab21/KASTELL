"""Prompt sent to the LLM. Kept in one file so it is easy to read, tweak and compare."""

import json

from kastell.classify.categories import CATEGORIES

SYSTEM_PROMPT = """You are a network analyst. You classify internet domains seen in DNS logs.
For each domain, identify the service it belongs to, the company that owns it, and ONE
category from this closed list:

{categories}

Rules:
- Answer ONLY with JSON of the form {{"results": [{{"domain": ..., "service": ...,
  "company": ..., "category": ..., "confidence": ...}}]}}.
- One result per input domain, with the domain copied exactly.
- confidence is a number between 0 and 1. Use a low value when you are guessing.
- If you do not know the company, write "Unknown".

Example:
{example}
"""

EXAMPLE = {
    "results": [
        {
            "domain": "googlevideo.com",
            "service": "YouTube",
            "company": "Google",
            "category": "video_streaming",
            "confidence": 0.95,
        }
    ]
}


def system_prompt() -> str:
    categories = "\n".join(f"- {name}: {desc}" for name, desc in CATEGORIES.items())
    return SYSTEM_PROMPT.format(categories=categories, example=json.dumps(EXAMPLE))


def user_prompt(domains: list[str]) -> str:
    return "Classify these domains:\n" + "\n".join(domains)
