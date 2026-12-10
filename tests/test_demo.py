from typer.testing import CliRunner

from kastell.cli import app


def test_demo_runs_offline_and_writes_report(tmp_path, monkeypatch):
    # the demo changes these two variables; monkeypatch puts them back afterwards
    monkeypatch.setenv("KASTELL_DATA_DIR", "unused")
    monkeypatch.setenv("LLM_ENABLED", "true")
    result = CliRunner().invoke(app, ["demo", "--out-dir", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert "From LLM        : 0 (0 LLM calls)" in result.output
    page = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert "dev-smarttv0c" in page
    assert (tmp_path / "graph.ttl").stat().st_size > 0
