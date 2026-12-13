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


def test_benchmark_uses_the_synthetic_graph_not_your_data(tmp_path, monkeypatch):
    """An LLM that answers with the reference queries must score 10/10, whatever the
    user's own database holds (here: an empty data folder)."""
    import json

    from kastell import cli
    from kastell.graph.nl_questions import QUESTIONS

    class ReferenceLLM:
        def __init__(self):
            self.queries = [q["sparql"] for q in QUESTIONS]

        def chat(self, messages, schema=None):
            if schema is not None and schema.__name__ == "SparqlReply":
                return json.dumps({"sparql": self.queries.pop(0)})
            return json.dumps({"answer": "ok"})

    monkeypatch.setenv("KASTELL_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setattr(cli, "_llm_client", lambda s: ReferenceLLM())
    result = runner.invoke(app, ["ask", "--benchmark"])
    assert result.exit_code == 0, result.stdout
    assert "Execution accuracy: 10/10" in result.stdout
