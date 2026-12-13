"""Classification tests use a fake LLM: no network, no API key, fully reproducible."""

import json

import httpx

from kastell.classify.cache import LabelCache
from kastell.classify.classifier import classify_batch, classify_domains
from kastell.classify.llm_client import LLMClient


def label(domain, category="video_streaming"):
    return {
        "domain": domain,
        "service": "S",
        "company": "C",
        "category": category,
        "confidence": 0.9,
    }


class FakeLLM:
    """Replays scripted answers and records every conversation it receives."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []

    def chat(self, messages, schema=None):
        self.calls.append(list(messages))
        return self.answers.pop(0)


def test_valid_answer_needs_one_call():
    llm = FakeLLM([json.dumps({"results": [label("a.com"), label("b.com")]})])
    labels, calls = classify_batch(llm, ["a.com", "b.com"])
    assert calls == 1
    assert {lb.domain for lb in labels} == {"a.com", "b.com"}


def test_invalid_json_is_retried_with_feedback():
    llm = FakeLLM(["this is not json", json.dumps({"results": [label("a.com")]})])
    labels, calls = classify_batch(llm, ["a.com"])
    assert calls == 2
    assert labels[0].domain == "a.com"
    assert "Invalid answer" in llm.calls[1][-1]["content"]  # the model was told what failed


def test_category_outside_the_list_is_rejected():
    bad = json.dumps({"results": [label("a.com", category="cooking")]})
    good = json.dumps({"results": [label("a.com")]})
    labels, calls = classify_batch(FakeLLM([bad, good]), ["a.com"])
    assert calls == 2
    assert labels[0].category == "video_streaming"


def test_missing_domains_are_asked_again():
    llm = FakeLLM(
        [json.dumps({"results": [label("a.com")]}), json.dumps({"results": [label("b.com")]})]
    )
    labels, calls = classify_batch(llm, ["a.com", "b.com"])
    assert calls == 2
    assert "b.com" in llm.calls[1][-1]["content"]


def test_gives_up_after_max_attempts():
    labels, calls = classify_batch(FakeLLM(["x", "y", "z"]), ["a.com"], max_attempts=3)
    assert calls == 3
    assert labels == []


def test_cache_means_second_run_makes_no_llm_calls(tmp_path):
    cache = LabelCache(tmp_path / "t.sqlite")
    llm = FakeLLM([json.dumps({"results": [label("a.com")]})])
    first = classify_domains(
        ["a.com", "ads.x.com"], cache, llm, blocklist={"x.com"}, blocklist_mode="shortcut"
    )
    assert (first.from_llm, first.from_blocklist, first.llm_calls) == (1, 1, 1)

    second = classify_domains(["a.com", "ads.x.com"], cache, FakeLLM([]), blocklist={"x.com"})
    assert (second.from_cache, second.llm_calls) == (2, 0)


def test_hint_mode_lets_the_llm_overrule_the_blocklist(tmp_path):
    cache = LabelCache(tmp_path / "t.sqlite")
    answer = {"results": [label("a.com"), label("cdn.x.com", category="infrastructure")]}
    llm = FakeLLM([json.dumps(answer)])
    stats = classify_domains(
        ["a.com", "cdn.x.com"], cache, llm, blocklist={"x.com"}, blocklist_mode="hint"
    )
    assert (stats.from_blocklist, stats.hinted, stats.from_llm) == (0, 1, 2)
    prompt = llm.calls[0][-1]["content"]
    hint = prompt.split("Hint:")[1]
    assert "cdn.x.com" in hint and "a.com" not in hint.replace("cdn.x.com", "")
    labels = {lb.domain: lb.category for lb, _ in cache.all()}
    assert labels["cdn.x.com"] == "infrastructure"  # the LLM's answer wins over the list


def test_default_mode_never_shows_the_list_to_the_llm(tmp_path):
    cache = LabelCache(tmp_path / "t.sqlite")
    answer = {"results": [label("a.com"), label("cdn.x.com", category="infrastructure")]}
    llm = FakeLLM([json.dumps(answer)])
    stats = classify_domains(["a.com", "cdn.x.com"], cache, llm, blocklist={"x.com"})
    assert (stats.from_blocklist, stats.hinted, stats.from_llm) == (0, 0, 2)
    assert "Hint:" not in llm.calls[0][-1]["content"]


def test_without_llm_the_blocklist_still_labels(tmp_path):
    cache = LabelCache(tmp_path / "t.sqlite")
    stats = classify_domains(["a.com", "ads.x.com"], cache, None, blocklist={"x.com"})
    assert stats.from_blocklist == 1
    assert stats.failed == ["a.com"]


def test_batches_of_fifty(tmp_path):
    domains = [f"d{i}.com" for i in range(120)]
    answers = [
        json.dumps({"results": [label(d) for d in sorted(domains)[i : i + 50]]})
        for i in range(0, 120, 50)
    ]
    stats = classify_domains(domains, LabelCache(tmp_path / "t.sqlite"), FakeLLM(answers), set())
    assert stats.llm_calls == 3  # 50 + 50 + 20
    assert stats.from_llm == 120


def test_http_client_sends_openai_compatible_request():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    client = LLMClient(
        "http://llm.test/v1/",
        "secret",
        "qwen2.5:7b",
        http=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    assert client.chat([{"role": "user", "content": "hi"}]) == "{}"
    assert seen["url"] == "http://llm.test/v1/chat/completions"
    assert seen["auth"] == "Bearer secret"
    assert seen["body"]["model"] == "qwen2.5:7b"
    assert seen["body"]["temperature"] == 0


def test_json_schema_mode_sends_the_category_list():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    client = LLMClient(
        "http://localhost:8080/v1",
        "",
        "qwen3.6-27b-Q4_K_M",
        http=httpx.Client(transport=httpx.MockTransport(handler)),
        json_mode="json_schema",
        max_tokens=1234,
    )
    from kastell.classify.models import LabelBatch

    client.chat([{"role": "user", "content": "hi"}], schema=LabelBatch)
    fmt = seen["body"]["response_format"]
    assert fmt["type"] == "json_schema"
    category = fmt["json_schema"]["schema"]["$defs"]["DomainLabel"]["properties"]["category"]
    assert "ads_tracking" in category["enum"]
    assert seen["body"]["max_tokens"] == 1234


def test_http_error_shows_the_provider_explanation():
    import pytest

    from kastell.classify.llm_client import LLMError

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": {"message": "model qwen2.5:7b not found"}})

    client = LLMClient(
        "https://llm.test/v1",
        "k",
        "qwen2.5:7b",
        http=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    with pytest.raises(LLMError) as err:
        client.chat([{"role": "user", "content": "hi"}])
    assert "404" in str(err.value)
    assert "not found" in str(err.value)
    assert "qwen2.5:7b" in str(err.value)


def _client(handler, **kwargs):
    return LLMClient(
        "https://llm.test/v1",
        "k",
        "m",
        http=httpx.Client(transport=httpx.MockTransport(handler)),
        sleep=lambda _: None,  # tests do not really wait
        **kwargs,
    )


def test_overloaded_server_is_retried():
    answers = [httpx.Response(503, text="overloaded")] * 2 + [
        httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
    ]
    calls = []

    def handler(request):
        calls.append(request)
        return answers[len(calls) - 1]

    assert _client(handler).chat([{"role": "user", "content": "hi"}]) == "ok"
    assert len(calls) == 3


def test_retries_give_up_with_the_last_error():
    import pytest

    from kastell.classify.llm_client import RETRY_WAITS, LLMError

    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(503, text="model is overloaded")

    with pytest.raises(LLMError, match="overloaded"):
        _client(handler).chat([{"role": "user", "content": "hi"}])
    assert len(calls) == len(RETRY_WAITS) + 1


def test_timeout_is_retried_then_reported():
    import pytest

    from kastell.classify.llm_client import RETRY_WAITS, LLMError

    calls = []

    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout("too slow", request=request)

    with pytest.raises(LLMError, match="No answer"):
        _client(handler).chat([{"role": "user", "content": "hi"}])
    assert len(calls) == len(RETRY_WAITS) + 1


def test_wrong_key_is_not_retried():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(401, text="invalid key")

    import pytest

    from kastell.classify.llm_client import LLMError

    with pytest.raises(LLMError):
        _client(handler).chat([{"role": "user", "content": "hi"}])
    assert len(calls) == 1
