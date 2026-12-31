from __future__ import annotations

import logging
from uuid import UUID

from fastapi.testclient import TestClient

from alfabetia_rural.api.app import app, get_store


class _BrokenStore:
    def list_segments(self, limit=None, offset=0):
        raise RuntimeError("SECRET_INTERNAL_STACK_DETAIL")

    def count_segments(self):
        raise RuntimeError("SECRET_INTERNAL_STACK_DETAIL")


def test_unhandled_exception_returns_generic_500_with_correlation_id(caplog) -> None:
    app.dependency_overrides[get_store] = lambda: _BrokenStore()
    try:
        with (
            caplog.at_level(logging.ERROR, logger="alfabetia_rural.api"),
            TestClient(app, raise_server_exceptions=False) as client,
        ):
            response = client.get("/api/v1/segments")

        assert response.status_code == 500
        assert "SECRET_INTERNAL_STACK_DETAIL" not in response.text

        body = response.json()
        assert body["detail"] == "Error interno del servidor."
        cid = body["correlation_id"]
        UUID(cid)  # Valida formato UUID
        assert response.headers.get("X-Correlation-ID") == cid
        assert any(cid in rec.message for rec in caplog.records)
    finally:
        app.dependency_overrides.clear()
