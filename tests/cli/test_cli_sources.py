from typer.testing import CliRunner

import alte_cli.main as cli
from alte_cli.main import app

runner = CliRunner()


def test_sources_lists_rows(monkeypatch):
    class FakeClient:
        def __init__(self, *a, **k): ...
        def list_sources(self):
            return [{
                "id": "src_1", "status": "ready", "type": "file",
                "chunk_count": 3, "title": "Note", "original_filename": "note.txt",
            }]

    monkeypatch.setattr(cli, "AlteClient", FakeClient)
    result = runner.invoke(app, ["sources"])
    assert result.exit_code == 0
    assert "src_1" in result.stdout
    assert "ready" in result.stdout
    assert "Note" in result.stdout


def test_sources_empty(monkeypatch):
    class FakeClient:
        def __init__(self, *a, **k): ...
        def list_sources(self):
            return []

    monkeypatch.setattr(cli, "AlteClient", FakeClient)
    result = runner.invoke(app, ["sources"])
    assert result.exit_code == 0
    assert "(no sources)" in result.stdout
