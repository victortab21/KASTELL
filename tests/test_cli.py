from typer.testing import CliRunner

from kastell import __version__
from kastell.cli import app

runner = CliRunner()


def test_version_command():
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout


def test_report_warns_about_unclassified_domains(tmp_path, monkeypatch):
    monkeypatch.setenv("KASTELL_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LLM_ENABLED", "false")
    imported = runner.invoke(app, ["capture", "import-jsonl", "examples/sample_capture.jsonl"])
    assert imported.exit_code == 0, imported.output
    # nothing classified yet: every domain is missing a label
    result = runner.invoke(app, ["report", "--no-llm", "--out", str(tmp_path / "r.html")])
    assert result.exit_code == 0, result.output
    assert "not classified yet" in result.output
    assert "kastell classify run" in result.output
