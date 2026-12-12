"""Minimal client for any OpenAI-compatible chat API (Ollama, llama.cpp, vLLM, OpenAI...).

All of them accept POST {base_url}/chat/completions with the same JSON body, so one
small function covers every server. We use httpx directly instead of the `openai`
package: it is one HTTP call, and it is easy to fake in tests.
"""

import time

import httpx
from pydantic import BaseModel


class LLMError(RuntimeError):
    """The LLM server answered with an error. The message includes its explanation."""


# Answers that usually go away if we wait a bit: rate limit, overloaded server (Gemini's
# free tier sends 503 "model is overloaded" quite often), gateway errors.
RETRY_STATUS = {429, 500, 502, 503, 504}
RETRY_WAITS = (5, 15, 30)  # seconds before each retry: 3 retries, about 50 s in total


class LLMClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        http: httpx.Client | None = None,
        json_mode: str = "json_object",
        max_tokens: int = 4096,
        timeout: float = 120,
        sleep=time.sleep,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.json_mode = json_mode
        self.max_tokens = max_tokens
        # Big local models can be slow: raise LLM_TIMEOUT (e.g. 600) on the UPM server.
        self.http = http or httpx.Client(timeout=timeout)
        self.sleep = sleep
        self.headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    def chat(self, messages: list[dict], schema: type[BaseModel] | None = None) -> str:
        """Send the conversation, return the assistant's text.

        Temporary failures (see RETRY_STATUS, or no answer before the timeout) are retried
        a few times. Other errors (wrong key, unknown model...) fail at once.
        """
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,  # same input -> (almost) same output: reproducible labels
            "max_tokens": self.max_tokens,
            "response_format": self._response_format(schema),
        }
        url = f"{self.base_url}/chat/completions"
        for wait in (*RETRY_WAITS, None):  # None = last attempt, no more retries
            try:
                response = self.http.post(url, headers=self.headers, json=body)
            except httpx.TransportError as err:  # timeout, connection refused...
                if wait is None:
                    raise LLMError(f"No answer from {url} (model {self.model!r}): {err!r}") from err
                self.sleep(wait)
                continue
            if response.status_code in RETRY_STATUS and wait is not None:
                self.sleep(wait)
                continue
            break
        if response.is_error:
            # Providers explain the problem in the body ("model not found", "invalid key"...).
            raise LLMError(
                f"{response.status_code} from {response.request.url} "
                f"(model {self.model!r}): {response.text[:500]}"
            )
        return response.json()["choices"][0]["message"]["content"]

    def _response_format(self, schema: type[BaseModel] | None) -> dict:
        """How we ask for JSON.

        json_object: "answer with any valid JSON" (OpenAI, Groq, Gemini, Ollama).
        json_schema: "answer with JSON of exactly this shape". llama.cpp turns the schema
        into a grammar, so the model *cannot* produce invalid JSON or a category outside
        the list. Format errors disappear; only content errors are left to measure.
        """
        if self.json_mode == "json_schema" and schema is not None:
            return {
                "type": "json_schema",
                "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema()},
            }
        return {"type": "json_object"}
