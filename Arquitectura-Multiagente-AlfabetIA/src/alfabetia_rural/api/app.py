from __future__ import annotations

from fastapi import FastAPI, HTTPException

from alfabetia_rural.bootstrap import build_orchestrator, build_store
from alfabetia_rural.domain.enums import ConsentScope, ReviewStatus
from alfabetia_rural.domain.models import EventEnvelope
from alfabetia_rural.services.cold_start import run_cold_start
from fastapi.middleware.cors import CORSMiddleware

store = build_store()
orchestrator = build_orchestrator(store=store)
app = FastAPI(
    title="AlfabetIA Rural", 
    version="0.3.0",
    swagger_ui_parameters={"syntaxHighlight": False}
)

origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,     # Permite los orígenes definidos arriba
    allow_credentials=True,
    allow_methods=["*"],       # Permite todos los métodos (GET, POST, OPTIONS, etc.)
    allow_headers=["*"],       # Permite todos los encabezados
)
@app.get("/health")
def health() -> dict:
    llm = orchestrator.explanation.llm
    provider = llm.provider_name if hasattr(llm, "provider_name") else "unknown"
    model = getattr(llm, "model", "stub")
    return {"status": "ok", "llm_provider": provider, "llm_model": model}

@app.get("/agents/status")
def agents_status() -> dict:
    status = orchestrator.observability.get_system_status()
    return status.model_dump(mode="json")


@app.post("/events")
def ingest_event(event: EventEnvelope) -> dict:
    return orchestrator.process_event(event)


@app.get("/participants")
def list_participants() -> list[dict]:
    """Lista todos los participantes con modelo mental activo."""
    models = store.list_mental_models()
    result = []
    seen = set()
    for m in models:
        if m.pid not in seen:
            seen.add(m.pid)
            result.append({
                "pid": m.pid,
                "revision": m.revision,
                "confidence": m.confidence,
                "nodes": len(m.nodes),
                "edges": len(m.edges),
            })
    return result


@app.get("/participants/{pid}/mental-model")
def get_model(pid: str) -> dict:
    model = store.load_mental_model(pid)
    if not model:
        raise HTTPException(status_code=404, detail="Modelo mental no encontrado")
    return model.model_dump(mode="json")


@app.get("/participants/{pid}/route")
def get_route(pid: str) -> dict:
    route = store.latest_route(pid)
    if not route:
        raise HTTPException(status_code=404, detail="Ruta no encontrada")
    return route.model_dump(mode="json")


@app.get("/segments")
def list_segments() -> list[dict]:
    return [s.model_dump(mode="json") for s in store.list_segments()]


@app.get("/reviews")
def list_reviews(status: ReviewStatus | None = None) -> list[dict]:
    return [r.model_dump(mode="json") for r in store.list_reviews(status=status)]


@app.post("/reviews/{review_id}/approve")
def approve_review(review_id: str, resolved_by: str = "human") -> dict:
    try:
        store.update_review_status(review_id, ReviewStatus.approved, resolved_by=resolved_by)
    except KeyError:
        raise HTTPException(status_code=404, detail="Revisión no encontrada") from None
    return {"review_id": review_id, "status": "approved"}


@app.post("/reviews/{review_id}/reject")
def reject_review(review_id: str, resolved_by: str = "human", note: str | None = None) -> dict:
    try:
        store.update_review_status(review_id, ReviewStatus.rejected, resolved_by=resolved_by, note=note)
    except KeyError:
        raise HTTPException(status_code=404, detail="Revisión no encontrada") from None
    return {"review_id": review_id, "status": "rejected"}


@app.post("/participants/{pid}/revoke")
def revoke(pid: str, scope: ConsentScope | None = None, reason: str | None = None) -> dict:
    record = store.revoke_pid(pid, scope=scope, reason=reason)
    return record.model_dump(mode="json")


@app.get("/audit")
def audit() -> list[dict]:
    return store.list_audit()


@app.get("/participants/consents")
def list_consents() -> list[dict]:
    return store.list_participant_consents()


@app.get("/deltas")
def deltas() -> list[dict]:
    return [d.model_dump(mode="json") for d in store.list_deltas()]


@app.post("/demo/cold-start")
def demo(use_stub: bool = False) -> dict:
    global orchestrator
    if use_stub:
        # Actualiza el orquestador global forzando el uso de stubs
        orchestrator = build_orchestrator(store=store, force_stub_llm=True)
        return run_cold_start(orchestrator, store)
    else:
        # Actualiza el orquestador global para usar el proveedor real (ej. Ollama)
        orchestrator = build_orchestrator(store=store, force_stub_llm=False)
        return run_cold_start(orchestrator, store)

@app.get("/dashboard/summary")
def dashboard_summary() -> dict:
    return store.get_dashboard_summary()
