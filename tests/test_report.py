import json
from datetime import UTC, datetime

from kastell.classify.models import DomainLabel
from kastell.normalize import normalize
from kastell.report.build import build_report
from kastell.report.stats import compute, template_summary
from kastell.storage import DnsRecord

T = datetime(2026, 1, 15, 19, 0, tzinfo=UTC)
LABELS = {
    "www.youtube.com": DomainLabel(
        domain="www.youtube.com",
        service="YouTube",
        company="Google",
        category="video_streaming",
        confidence=0.9,
    ),
    "connect.facebook.net": DomainLabel(
        domain="connect.facebook.net",
        service="Meta Pixel",
        company="Meta",
        category="ads_tracking",
        confidence=0.9,
    ),
}


def queries():
    recs = [
        DnsRecord(T, "dev-a", "www.youtube.com", "A", "synthetic"),
        DnsRecord(T, "dev-a", "www.youtube.com", "A", "synthetic"),
        DnsRecord(T, "dev-a", "connect.facebook.net", "A", "synthetic"),
        DnsRecord(T, "dev-a", "ads.doubleclick.net", "A", "synthetic"),  # blocklist only
        DnsRecord(T, "dev-b", "www.youtube.com", "A", "synthetic"),
    ]
    return normalize(recs, blocklist={"doubleclick.net"})


def test_stats_count_tracking_from_labels_and_blocklist():
    stats = compute(queries(), LABELS)
    a = next(d for d in stats.devices if d.device == "dev-a")
    assert (a.queries, a.tracking) == (4, 2)
    assert a.data_receivers == {"Meta": 1, "doubleclick.net *": 1}
    assert stats.tracking_share == 2 / 5


def test_template_summary_mentions_tracking_share():
    a = compute(queries(), LABELS).devices[0]
    assert "50%" in template_summary(a)


class FakeLLM:
    def __init__(self, reply):
        self.reply = reply

    def chat(self, messages, schema=None):
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def test_report_without_llm(tmp_path):
    out = build_report(queries(), LABELS, tmp_path / "r.html")
    page = out.read_text(encoding="utf-8")
    assert "dev-a" in page and "dev-b" in page
    assert "data:image/png;base64," in page
    assert "template (no LLM)" in page


def test_report_uses_llm_summary_and_survives_llm_errors(tmp_path):
    good = FakeLLM(json.dumps({"summary": "Mostly YouTube tonight."}))
    page = build_report(queries(), LABELS, tmp_path / "a.html", good).read_text(encoding="utf-8")
    assert "Mostly YouTube tonight." in page

    broken = FakeLLM(RuntimeError("server down"))
    page = build_report(queries(), LABELS, tmp_path / "b.html", broken).read_text(encoding="utf-8")
    assert "dev-a mostly used" in page  # fell back to the template summary


def test_device_names_from_local_file(tmp_path):
    from kastell.report.build import load_device_names

    f = tmp_path / "devices.toml"
    f.write_text('[names]\n"dev-a" = "Smart TV"\n', encoding="utf-8")
    names = load_device_names(f)
    assert names == {"dev-a": "Smart TV"}
    assert load_device_names(tmp_path / "missing.toml") == {}
    page = build_report(queries(), LABELS, tmp_path / "r.html", device_names=names)
    assert "Smart TV (dev-a)" in page.read_text(encoding="utf-8")


def test_spanish_summaries_ask_the_llm_for_castellano(tmp_path):
    seen = []

    class Recorder(FakeLLM):
        def chat(self, messages, schema=None):
            seen.append(messages[0]["content"])
            return self.reply

    llm = Recorder(json.dumps({"summary": "Sobre todo YouTube."}))
    page = build_report(queries(), LABELS, tmp_path / "es.html", llm, language="es")
    assert "Sobre todo YouTube." in page.read_text(encoding="utf-8")
    assert seen and all("castellano" in s for s in seen)


def test_chart_has_a_single_other_entry():
    from kastell.report.charts import category_colors, chart_series

    colors = category_colors(["infrastructure", "other", "web_browsing"])
    assert "other" not in colors  # the real category joins the grey group
    assert chart_series(colors).count("other") == 1
    assert chart_series({"other": "#257de0", "video": "#f47230"}) == ["video", "other"]
