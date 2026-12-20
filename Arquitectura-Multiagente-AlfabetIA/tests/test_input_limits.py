from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from alfabetia_rural.api.app import app


def test_chat_and_event_reject_empty_or_oversized_messages(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ALFABETIA_DB_PATH", str(tmp_path / "limits.db"))
    monkeypatch.setenv("ALFABETIA_FORCE_STUB_LLM", "1")

    with TestClient(app) as client:
        # ChatRequest vacío o excedido -> 422
        assert client.post("/participants/p1/chat", json={"message": ""}).status_code == 422
        assert client.post("/participants/p1/chat", json={"message": "a" * 4001}).status_code == 422

        # EventEnvelope vacío o excedido -> 422
        base_event = {
            "sid": "s1",
            "pid": "p1",
            "channel": "text",
            "consent": {},
        }
        assert client.post("/events", json={**base_event, "content": ""}).status_code == 422
        assert client.post("/events", json={**base_event, "content": "a" * 4001}).status_code == 422

        # Caso válido en el límite -> 200
        ok_chat = client.post("/participants/p1/chat", json={"message": "a"})
        assert ok_chat.status_code == 200
