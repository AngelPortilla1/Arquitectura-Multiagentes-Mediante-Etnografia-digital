from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from alfabetia_rural.api.app import app
from alfabetia_rural.api.schemas import DEFAULT_PAGE_LIMIT, MAX_PAGE_LIMIT

PAGINATED_V1_PATHS = {
    "/api/v1/participants",
    "/api/v1/participants/consents",
    "/api/v1/participants/{pid}/chat/history",
    "/api/v1/segments",
    "/api/v1/reviews",
    "/api/v1/audit",
    "/api/v1/deltas",
}


def _resolve_ref(schema: dict, ref: str) -> dict:
    assert ref.startswith("#/components/schemas/")
    name = ref.split("/")[-1]
    return schema["components"]["schemas"][name]


def test_openapi_schema_uses_v1_and_typed_response_models(tmp_path: Path, monkeypatch) -> None:
    """Valida H-12: rutas versionadas en /api/v1, /health en raíz, paginación y response_model en OpenAPI."""
    monkeypatch.setenv("ALFABETIA_DB_PATH", str(tmp_path / "openapi.db"))
    monkeypatch.setenv("ALFABETIA_FORCE_STUB_LLM", "1")

    with TestClient(app) as client:
        resp = client.get("/openapi.json")
        assert resp.status_code == 200
        schema = resp.json()

    paths: dict[str, dict] = schema["paths"]
    assert "/health" in paths
    assert len(paths) == 24
    for auth_path in (
        "/api/v1/auth/login",
        "/api/v1/auth/refresh",
        "/api/v1/auth/logout",
        "/api/v1/auth/me",
    ):
        assert auth_path in paths

    for path, methods in paths.items():
        assert path == "/health" or path.startswith("/api/v1/"), f"Ruta no versionada en OpenAPI: {path}"
        for method, operation in methods.items():
            ok_response = operation["responses"]["200"]
            app_json = ok_response["content"]["application/json"]["schema"]
            # Ningún endpoint debe exponer un objeto genérico sin esquema tipado
            assert "$ref" in app_json or app_json.get("type") == "array", (
                f"Esquema de respuesta sin response_model tipado en {method.upper()} {path}: {app_json}"
            )
            if app_json.get("type") == "array":
                assert "$ref" in app_json["items"], (
                    f"Elementos sin tipo en lista de {method.upper()} {path}: {app_json}"
                )

    for path in PAGINATED_V1_PATHS:
        assert path in paths
        get_op = paths[path]["get"]
        params = {p["name"]: p for p in get_op.get("parameters", [])}
        assert "limit" in params and "offset" in params

        limit_schema = params["limit"]["schema"]
        assert limit_schema["minimum"] == 1
        assert limit_schema["maximum"] == MAX_PAGE_LIMIT
        assert limit_schema["default"] == DEFAULT_PAGE_LIMIT

        offset_schema = params["offset"]["schema"]
        assert offset_schema["minimum"] == 0
        assert offset_schema["default"] == 0

        resp_ref = get_op["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
        page_schema = _resolve_ref(schema, resp_ref)
        props = page_schema["properties"]
        assert {"items", "total", "limit", "offset", "has_more"}.issubset(props.keys())


def test_api_v1_end_to_end_contract_and_pagination(tmp_path: Path, monkeypatch) -> None:
    """Prueba de integración completa sobre /api/v1 verificando contratos y paginación real."""
    monkeypatch.setenv("ALFABETIA_DB_PATH", str(tmp_path / "v1_e2e.db"))
    monkeypatch.setenv("ALFABETIA_FORCE_STUB_LLM", "1")

    with TestClient(app) as client:
        # 1. Salud y observabilidad
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        agents = client.get("/api/v1/agents/status")
        assert agents.status_code == 200
        assert len(agents.json()["agents"]) == 10

        # 2. Cold-start para poblar múltiples participantes, segmentos, revisiones, deltas y auditoría
        cold_start = client.post("/api/v1/demo/cold-start?use_stub=true")
        assert cold_start.status_code == 200
        cold_body = cold_start.json()
        assert len(cold_body["outcomes"]) == 5
        assert len(cold_body["mental_models"]) >= 5

        # 3. Evento explícito y chat multi-turno
        event_resp = client.post(
            "/api/v1/events",
            json={
                "sid": "sid-v1-1",
                "pid": "p-extra",
                "channel": "text",
                "content": "Quiero comprender cómo protege mis datos una recomendación agrícola.",
                "consent": {},
            },
        )
        assert event_resp.status_code == 200
        assert event_resp.json()["status"] in {"ok", "ok_with_review", "review", "blocked"}

        for idx in range(3):
            chat_resp = client.post(
                "/api/v1/participants/chat-p1/chat",
                json={"message": f"Turno {idx + 1}: quiero aprender sobre IA en la vereda."},
            )
            assert chat_resp.status_code == 200
            assert chat_resp.json()["status"] == "ok"

        # 4. Modelo mental y generación/lectura de ruta
        mm = client.get("/api/v1/participants/chat-p1/mental-model")
        assert mm.status_code == 200
        assert mm.json()["pid"] == "chat-p1"

        gen_route = client.post("/api/v1/participants/chat-p1/route/generate")
        assert gen_route.status_code == 200
        assert gen_route.json()["pid"] == "chat-p1"

        get_route = client.get("/api/v1/participants/chat-p1/route")
        assert get_route.status_code == 200
        assert get_route.json()["pid"] == "chat-p1"

        # 5. Recalcular segmentos y resumen de dashboard
        recalc = client.post("/api/v1/segments/recalculate?use_stub=true")
        assert recalc.status_code == 200
        assert isinstance(recalc.json(), list)
        assert len(recalc.json()) >= 1

        summary = client.get("/api/v1/dashboard/summary")
        assert summary.status_code == 200
        assert summary.json()["active_participants"] >= 6

        # 6. Paginación en /participants
        p_page1 = client.get("/api/v1/participants?limit=2&offset=0").json()
        p_page2 = client.get("/api/v1/participants?limit=2&offset=2").json()
        assert p_page1["limit"] == 2
        assert p_page1["offset"] == 0
        assert p_page1["total"] >= 6
        assert p_page1["has_more"] is True
        assert len(p_page1["items"]) == 2
        assert len(p_page2["items"]) == 2
        assert {i["pid"] for i in p_page1["items"]}.isdisjoint({i["pid"] for i in p_page2["items"]})

        # 7. Paginación en /participants/consents
        c_page1 = client.get("/api/v1/participants/consents?limit=2&offset=0").json()
        c_page2 = client.get("/api/v1/participants/consents?limit=2&offset=2").json()
        assert c_page1["total"] >= 5
        assert len(c_page1["items"]) == 2
        assert c_page1["has_more"] is True
        assert {i["pid"] for i in c_page1["items"]}.isdisjoint({i["pid"] for i in c_page2["items"]})

        # 8. Paginación en /participants/{pid}/chat/history (saludo + 3 user + 3 assistant = 7 turnos)
        h_page1 = client.get("/api/v1/participants/chat-p1/chat/history?limit=3&offset=0").json()
        h_page2 = client.get("/api/v1/participants/chat-p1/chat/history?limit=3&offset=3").json()
        h_page3 = client.get("/api/v1/participants/chat-p1/chat/history?limit=3&offset=6").json()
        assert h_page1["total"] == 7
        assert len(h_page1["items"]) == 3 and h_page1["has_more"] is True
        assert len(h_page2["items"]) == 3 and h_page2["has_more"] is True
        assert len(h_page3["items"]) == 1 and h_page3["has_more"] is False

        # 9. Paginación en /segments, /reviews, /audit y /deltas
        seg_page = client.get("/api/v1/segments?limit=1&offset=0").json()
        assert seg_page["total"] >= 1
        assert len(seg_page["items"]) == 1

        rev_page = client.get("/api/v1/reviews?status=pending&limit=2&offset=0").json()
        assert rev_page["total"] >= 2
        assert len(rev_page["items"]) == 2

        audit_page1 = client.get("/api/v1/audit?limit=3&offset=0").json()
        audit_page2 = client.get("/api/v1/audit?limit=3&offset=3").json()
        assert audit_page1["total"] >= 6
        assert len(audit_page1["items"]) == 3
        assert audit_page1["items"][0]["record_hash"] != audit_page2["items"][0]["record_hash"]

        delta_page = client.get("/api/v1/deltas?limit=2&offset=0").json()
        assert delta_page["total"] >= 5
        assert len(delta_page["items"]) == 2
        assert delta_page["has_more"] is True

        # 10. Aprobar/rechazar revisiones y revocar participante
        first_review_id = rev_page["items"][0]["review_id"]
        second_review_id = rev_page["items"][1]["review_id"]

        approve = client.post(f"/api/v1/reviews/{first_review_id}/approve")
        assert approve.status_code == 200
        assert approve.json() == {"review_id": first_review_id, "status": "approved"}

        reject = client.post(f"/api/v1/reviews/{second_review_id}/reject?note=revisar")
        assert reject.status_code == 200
        assert reject.json() == {"review_id": second_review_id, "status": "rejected"}

        revoke = client.post("/api/v1/participants/chat-p1/revoke?reason=prueba")
        assert revoke.status_code == 200
        assert revoke.json()["pid"] == "chat-p1"


def test_pagination_rejects_out_of_bounds_params(tmp_path: Path, monkeypatch) -> None:
    """Valida que limit y offset acotados rechazan valores fuera de rango con HTTP 422."""
    monkeypatch.setenv("ALFABETIA_DB_PATH", str(tmp_path / "bounds.db"))
    monkeypatch.setenv("ALFABETIA_FORCE_STUB_LLM", "1")

    with TestClient(app) as client:
        for base in ("/api/v1/participants", "/api/v1/audit", "/participants", "/audit"):
            assert client.get(f"{base}?limit=0").status_code == 422
            assert client.get(f"{base}?limit={MAX_PAGE_LIMIT + 1}").status_code == 422
            assert client.get(f"{base}?offset=-1").status_code == 422
            assert client.get(f"{base}?limit={MAX_PAGE_LIMIT}&offset=0").status_code == 200


def test_legacy_routes_preserve_array_contract_with_deprecation_headers(
    tmp_path: Path, monkeypatch
) -> None:
    """Los alias legacy mantienen arreglos JSON acotados para el frontend y emiten cabeceras de deprecación."""
    monkeypatch.setenv("ALFABETIA_DB_PATH", str(tmp_path / "legacy.db"))
    monkeypatch.setenv("ALFABETIA_FORCE_STUB_LLM", "1")

    with TestClient(app) as client:
        assert client.post("/api/v1/demo/cold-start?use_stub=true").status_code == 200

        v1_total = client.get("/api/v1/participants?limit=2&offset=0").json()["total"]
        legacy_resp = client.get("/participants?limit=2&offset=0")
        assert legacy_resp.status_code == 200
        assert isinstance(legacy_resp.json(), list)
        assert len(legacy_resp.json()) == 2
        assert legacy_resp.headers.get("Deprecation") == "true"
        assert legacy_resp.headers.get("Link") == '</api/v1/participants>; rel="successor-version"'
        assert legacy_resp.headers.get("X-Total-Count") == str(v1_total)

        legacy_audit = client.get("/audit?limit=3&offset=0")
        assert legacy_audit.status_code == 200
        assert isinstance(legacy_audit.json(), list)
        assert len(legacy_audit.json()) == 3
        assert legacy_audit.headers.get("Deprecation") == "true"
        assert legacy_audit.headers.get("Link") == '</api/v1/audit>; rel="successor-version"'
