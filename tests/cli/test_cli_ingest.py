from typer.testing import CliRunner

import alte_cli.main as cli
from alte_cli.main import app

runner = CliRunner()


def test_ingest_file_prints_id_and_status(monkeypatch, tmp_path):
    p = tmp_path / "n.txt"
    p.write_text("hi")

    class FakeClient:
        def __init__(self, *a, **k): ...
        def ingest_file(self, path, title=None):
            return {"source_id": "src_1", "status": "pending"}

    monkeypatch.setattr(cli, "AlteClient", FakeClient)
    result = runner.invoke(app, ["ingest", "file", str(p)])
    assert result.exit_code == 0
    assert "src_1" in result.stdout
    assert "pending" in result.stdout
