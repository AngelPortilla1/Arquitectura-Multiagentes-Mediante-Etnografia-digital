from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from alfabetia_rural.bootstrap import build_orchestrator, build_store
from alfabetia_rural.config import Settings, get_settings
from alfabetia_rural.domain.enums import ConsentScope, ReviewRole, ReviewStatus
from alfabetia_rural.domain.models import EventEnvelope
from alfabetia_rural.services.cold_start import run_cold_start
from alfabetia_rural.services.orchestrator import Orchestrator
from alfabetia_rural.services.segmentation import recalculate_and_save_segments
from alfabetia_rural.storage.sqlite_store import SQLiteStore


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    store = build_store(settings)
    orchestrator = build_orchestrator(store=store, settings=settings)
    app.state.settings = settings
    app.state.store = store
    app.state.orchestrator = orchestrator
    yield


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_store(request: Request) -> SQLiteStore:
    return request.app.state.store


def get_orchestrator(request: Request) -> Orchestrator:
    return request.app.state.orchestrator


def get_orchestrator_for_request(request: Request, use_stub: bool = False) -> Orchestrator:
    settings: Settings = request.app.state.settings
    if use_stub == settings.force_stub_llm:
        return request.app.state.orchestrator
    store: SQLiteStore = request.app.state.store
    return build_orchestrator(store=store, settings=settings, force_stub_llm=use_stub)


app = FastAPI(
    title="AlfabetIA Rural",
    version="0.3.0",
    lifespan=lifespan,
    swagger_ui_parameters={"syntaxHighlight": False},
)

# Orígenes permitidos para CORS.
# En desarrollo: localhost:5173
# En VPS: se agrega el dominio de producción vía variable de entorno
# ALFABETIA_CORS_ORIGIN=https://tu-dominio.com
_extra_origins = os.getenv("ALFABETIA_CORS_ORIGIN", "")
origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
for origin in _extra_origins.split(","):
    cleaned = origin.strip().rstrip("/")
    if cleaned and cleaned not in origins:
        origins.append(cleaned)


app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,     # Permite los orígenes definidos arriba
    allow_credentials=True,
    allow_methods=["*"],       # Permite todos los métodos (GET, POST, OPTIONS, etc.)
    allow_headers=["*"],       # Permite todos los encabezados
)

def get_cors_headers(request: Request) -> dict[str, str]:
    origin = request.headers.get("origin")
    headers: dict[str, str] = {}
    if origin and origin in origins:
        headers["Access-Control-Allow-Origin"] = origin
        headers["Access-Control-Allow-Credentials"] = "true"
        headers["Access-Control-Allow-Methods"] = "*"
        headers["Access-Control-Allow-Headers"] = "*"
    return headers

logger = logging.getLogger("alfabetia_rural.api")


@app.exception_handler(Exception)
def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    correlation_id = str(uuid4())
    logger.exception(
        "Unhandled server error [correlation_id=%s] %s %s",
        correlation_id,
        request.method,
        request.url.path,
    )
    headers = {**get_cors_headers(request), "X-Correlation-ID": correlation_id}
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Error interno del servidor.",
            "correlation_id": correlation_id,
        },
        headers=headers,
    )

@app.exception_handler(HTTPException)
def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers=get_cors_headers(request)
    )

@app.exception_handler(RequestValidationError)
def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"detail": exc.errors()},
        headers=get_cors_headers(request)
    )

@app.get("/health")
def health(orchestrator: Annotated[Orchestrator, Depends(get_orchestrator)]) -> dict:
    llm = orchestrator.explanation.llm
    provider = llm.provider_name if hasattr(llm, "provider_name") else "unknown"
    model = getattr(llm, "model", "stub")
    return {"status": "ok", "llm_provider": provider, "llm_model": model}


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    channel: str = "text"
    session_id: str | None = None
    consent: dict[str, Any] | None = None

@app.get("/agents/status")
def agents_status(orchestrator: Annotated[Orchestrator, Depends(get_orchestrator)]) -> dict:
    status = orchestrator.observability.get_system_status()
    return status.model_dump(mode="json")


@app.post("/events")
def ingest_event(
    event: EventEnvelope,
    orchestrator: Annotated[Orchestrator, Depends(get_orchestrator)],
) -> dict:
    return orchestrator.process_event(event)


@app.post("/participants/{pid}/chat")
def chat_turn(
    pid: str,
    req: ChatRequest,
    orchestrator: Annotated[Orchestrator, Depends(get_orchestrator)],
) -> dict:
    return orchestrator.process_chat_turn(
        pid=pid,
        text=req.message,
        channel=req.channel,
        session_id=req.session_id,
        consent_data=req.consent
    )


@app.get("/participants/{pid}/chat/history")
def chat_history(pid: str, store: Annotated[SQLiteStore, Depends(get_store)]) -> list[dict]:
    return store.get_dialogue_transcript(pid)


@app.get("/participants")
def list_participants(store: Annotated[SQLiteStore, Depends(get_store)]) -> list[dict]:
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
def get_model(pid: str, store: Annotated[SQLiteStore, Depends(get_store)]) -> dict:
    model = store.load_mental_model(pid)
    if not model:
        raise HTTPException(status_code=404, detail="Modelo mental no encontrado")
    return model.model_dump(mode="json")


@app.get("/participants/{pid}/route")
def get_route(pid: str, store: Annotated[SQLiteStore, Depends(get_store)]) -> dict:
    route = store.latest_route(pid)
    if not route:
        raise HTTPException(status_code=404, detail="Ruta no encontrada")
    return route.model_dump(mode="json")

@app.post("/participants/{pid}/route/generate")
def generate_route(
    pid: str,
    store: Annotated[SQLiteStore, Depends(get_store)],
    orchestrator: Annotated[Orchestrator, Depends(get_orchestrator)],
) -> dict:
    # 1. Intentar generar la ruta explícitamente a partir del modelo mental del chat
    model = store.load_mental_model(pid)
    if not model:
        raise HTTPException(status_code=404, detail="Modelo mental no encontrado para generar la ruta")
    
    # 2. Evaluar riesgos y equidad (AFAIR)
    fairness = orchestrator.fairness.evaluate(model)
    
    # 3. Proponer ruta (APLAN)
    route = orchestrator.planning.propose_route(model, fairness=fairness)
    
    # 4. Generar justificación (AEXPL)
    route = orchestrator.explanation.explain(model, route)
    
    # 5. Guardar ruta
    store.save_route(route)
    
    # 6. Registrar revisión curricular en cola (ASUP)
    orchestrator.supervisor.open_curricular_review(
        pid=pid,
        reason="ruta candidata generada dinámicamente a partir de chat etnográfico requiere revisión humana",
        payload=route.model_dump(mode="json"),
        role=ReviewRole.curriculum_team,
    )
    return route.model_dump(mode="json")


@app.get("/segments")
def list_segments(store: Annotated[SQLiteStore, Depends(get_store)]) -> list[dict]:
    return [s.model_dump(mode="json") for s in store.list_segments()]


@app.get("/reviews")
def list_reviews(
    store: Annotated[SQLiteStore, Depends(get_store)],
    status: ReviewStatus | None = None,
) -> list[dict]:
    return [r.model_dump(mode="json") for r in store.list_reviews(status=status)]


@app.post("/reviews/{review_id}/approve")
def approve_review(
    review_id: str,
    store: Annotated[SQLiteStore, Depends(get_store)],
    resolved_by: str = "human",
) -> dict:
    try:
        store.update_review_status(review_id, ReviewStatus.approved, resolved_by=resolved_by)
    except KeyError:
        raise HTTPException(status_code=404, detail="Revisión no encontrada") from None
    return {"review_id": review_id, "status": "approved"}


@app.post("/reviews/{review_id}/reject")
def reject_review(
    review_id: str,
    store: Annotated[SQLiteStore, Depends(get_store)],
    resolved_by: str = "human",
    note: str | None = None,
) -> dict:
    try:
        store.update_review_status(review_id, ReviewStatus.rejected, resolved_by=resolved_by, note=note)
    except KeyError:
        raise HTTPException(status_code=404, detail="Revisión no encontrada") from None
    return {"review_id": review_id, "status": "rejected"}


@app.post("/participants/{pid}/revoke")
def revoke(
    pid: str,
    store: Annotated[SQLiteStore, Depends(get_store)],
    scope: ConsentScope | None = None,
    reason: str | None = None,
) -> dict:
    record = store.revoke_pid(pid, scope=scope, reason=reason)
    return record.model_dump(mode="json")


@app.get("/audit")
def audit(store: Annotated[SQLiteStore, Depends(get_store)]) -> list[dict]:
    return store.list_audit()


@app.get("/participants/consents")
def list_consents(store: Annotated[SQLiteStore, Depends(get_store)]) -> list[dict]:
    return store.list_participant_consents()


@app.get("/deltas")
def deltas(store: Annotated[SQLiteStore, Depends(get_store)]) -> list[dict]:
    return [d.model_dump(mode="json") for d in store.list_deltas()]


@app.post("/demo/cold-start")
def demo(
    store: Annotated[SQLiteStore, Depends(get_store)],
    orchestrator: Annotated[Orchestrator, Depends(get_orchestrator_for_request)],
) -> dict:
    return run_cold_start(orchestrator, store)


@app.post("/segments/recalculate")
def recalculate_segments(
    store: Annotated[SQLiteStore, Depends(get_store)],
    orchestrator: Annotated[Orchestrator, Depends(get_orchestrator_for_request)],
) -> list[dict]:
    segments = recalculate_and_save_segments(orchestrator, store)
    return [s.model_dump(mode="json") for s in segments]


@app.get("/dashboard/summary")
def dashboard_summary(store: Annotated[SQLiteStore, Depends(get_store)]) -> dict:
    return store.get_dashboard_summary()
