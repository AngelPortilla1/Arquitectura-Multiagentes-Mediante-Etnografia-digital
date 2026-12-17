from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

import alfabetia_rural.api.app as api_app


def test_global_orchestrator_not_mutated_by_use_stub_calls(tmp_path: Path, monkeypatch) -> None:
    """Reproduce H-04: una llamada con use_stub=True no debe mutar el orquestador global para otras peticiones."""
    monkeypatch.setenv("ALFABETIA_DB_PATH", str(tmp_path / "concurrency.db"))
    monkeypatch.setenv("ALFABETIA_LLM_PROVIDER", "ollama")
    monkeypatch.setenv("ALFABETIA_FORCE_STUB_LLM", "0")

    with TestClient(api_app.app) as client:
        initial_health = client.get("/health")
        assert initial_health.status_code == 200
        initial_provider = initial_health.json()["llm_provider"]

        def run_stub_cold_start() -> int:
            resp = client.post("/demo/cold-start?use_stub=true")
            return resp.status_code

        def check_health() -> str:
            resp = client.get("/health")
            assert resp.status_code == 200
            return resp.json()["llm_provider"]

        with ThreadPoolExecutor(max_workers=4) as pool:
            f_cold = pool.submit(run_stub_cold_start)
            f_health = [pool.submit(check_health) for _ in range(4)]
            assert f_cold.result() == 200
            providers_seen = [f.result() for f in f_health]

        after_health = client.get("/health")
        assert after_health.status_code == 200
        assert after_health.json()["llm_provider"] == initial_provider
        assert all(p == initial_provider for p in providers_seen)
