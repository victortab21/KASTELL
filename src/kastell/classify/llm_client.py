"""Minimal client for any OpenAI-compatible chat API (Ollama, llama.cpp, vLLM, OpenAI...).

All of them accept POST {base_url}/chat/completions with the same JSON body, so one
small function covers every server. We use httpx directly instead of the `openai`
package: it is one HTTP call, and it is easy to fake in tests.
"""

import httpx


class LLMClient:
    def __init__(self, base_url: str, api_key: str, model: str, http: httpx.Client | None = None):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.http = http or httpx.Client(timeout=120)
        self.headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    def chat(self, messages: list[dict]) -> str:
        """Send the conversation, return the assistant's text."""
        response = self.http.post(
            f"{self.base_url}/chat/completions",
            headers=self.headers,
            json={
                "model": self.model,
                "messages": messages,
                "temperature": 0,  # same input -> (almost) same output: reproducible labels
                "response_format": {"type": "json_object"},  # ask for JSON only
            },
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]
