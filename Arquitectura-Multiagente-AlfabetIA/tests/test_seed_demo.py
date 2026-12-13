from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from alfabetia_rural.cli import app
from alfabetia_rural.storage.sqlite_store import SQLiteStore


def test_cli_seed_demo_creates_synthetic_conversations(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "seed_demo.db"
    monkeypatch.setenv("ALFABETIA_DB_PATH", str(db_path))

    runner = CliRunner()
    result = runner.invoke(app, ["seed-demo", "--participants", "2", "--turns", "2", "--stub-llm"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["participants"] == 2
    assert payload["turns_processed"] == 4
    assert payload["pids"] == ["demo-p1", "demo-p2"]

    store = SQLiteStore(db_path)
    for pid in payload["pids"]:
        transcript = store.get_dialogue_transcript(pid)
        assert len(transcript) >= 4
        assert store.load_mental_model(pid) is not None
