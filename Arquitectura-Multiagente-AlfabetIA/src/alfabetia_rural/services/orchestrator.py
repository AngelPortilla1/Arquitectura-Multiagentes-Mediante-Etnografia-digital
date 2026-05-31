from __future__ import annotations

from typing import Any

from alfabetia_rural.agents.acode import CodingAgent
from alfabetia_rural.agents.aethno import EthnographyAgent
from alfabetia_rural.agents.aexpl import ExplanationAgent
from alfabetia_rural.agents.afair import FairnessRiskAgent
from alfabetia_rural.agents.agov import GovernanceAgent
from alfabetia_rural.agents.aing import IngestionAgent
from alfabetia_rural.agents.amind import MentalModelAgent
from alfabetia_rural.agents.aplan import PlanningAgent
from alfabetia_rural.agents.asup import SupervisorAgent
from alfabetia_rural.agents.async_sync import AsyncSyncAgent
from alfabetia_rural.agents.base import AgentContext
from alfabetia_rural.domain.enums import ConsentScope, GateDecision, ReviewRole, ReviewStatus
from alfabetia_rural.domain.models import EventEnvelope, ReviewItem
from alfabetia_rural.domain.observability import AgentState
from alfabetia_rural.llm.base import LLMClientProtocol
from alfabetia_rural.services.observability import ObservabilityService
from alfabetia_rural.storage.sqlite_store import SQLiteStore


class Orchestrator:
    def __init__(
        self,
        store: SQLiteStore,
        codebook: dict[str, Any],
        l0: dict[str, Any],
        policies: dict[str, Any],
        llm: LLMClientProtocol,
        observability: ObservabilityService | None = None,
    ):
        self.observability = observability or ObservabilityService(store)
        context = AgentContext(store=store, codebook=codebook, l0=l0, policies=policies, observability=self.observability)
        self.context = context
        self.supervisor = SupervisorAgent(context)
        self.governance = GovernanceAgent(context)
        self.ingestion = IngestionAgent(context)
        self.ethnography = EthnographyAgent(context, llm=llm)
        self.coding = CodingAgent(context, llm=llm)
        self.mental = MentalModelAgent(context)
        self.fairness = FairnessRiskAgent(context)
        self.planning = PlanningAgent(context)
        self.explanation = ExplanationAgent(context, llm=llm)
        self.persistence = AsyncSyncAgent(context)

    def process_event(self, event: EventEnvelope) -> dict[str, Any]:
        # 1. AGOV
        self.observability.report_start("AGOV", "Validando gobernanza y consentimiento")
        governance = self.governance.validate(event)
        if governance.decision == GateDecision.block:
            self.observability.report_end("AGOV", state=AgentState.IDLE, task="Bloqueado por política")
            return {"status": "blocked", "stage": "AGOV", "reasons": governance.reasons}
        if governance.decision == GateDecision.review:
            has_approved = any(
                r.pid == event.pid and r.stage == "AGOV" and r.status == ReviewStatus.approved
                for r in self.context.store.list_reviews()
            )
            if not has_approved:
                self.supervisor.open_review(
                    ReviewItem(
                        pid=event.pid,
                        stage="AGOV",
                        reason="alcance de consentimiento restringido",
                        payload={**governance.model_dump(mode="json"), "event": event.model_dump(mode="json")},
                        required_role=ReviewRole.data_auditor,
                    )
                )
                self.observability.report_end("AGOV", state=AgentState.WAITING_REVIEW, task="Esperando validación de consentimiento")
                return {"status": "review", "stage": "AGOV", "governance": governance.model_dump(mode="json")}
        self.observability.report_end("AGOV")

        # 2. AING
        self.observability.report_start("AING", f"Normalizando relato de {event.pid}")
        segment = self.ingestion.normalize(event)
        if segment.needs_review:
            has_approved = any(
                r.pid == event.pid and r.stage == "AING" and r.status == ReviewStatus.approved
                for r in self.context.store.list_reviews()
            )
            if not has_approved:
                review = self.supervisor.open_review(
                    ReviewItem(
                        pid=event.pid,
                        stage="AING",
                        reason="baja confianza de transcripción/normalización",
                        payload={**segment.model_dump(mode="json"), "event": event.model_dump(mode="json")},
                        required_role=ReviewRole.facilitator,
                    )
                )
                self.observability.report_end("AING", state=AgentState.WAITING_REVIEW, task="Esperando revisión de normalización")
                return {"status": "review", "stage": "AING", "review_id": review.review_id, "segment": segment.model_dump(mode="json")}
        self.observability.report_end("AING")

        # 3. AETHNO
        self.observability.report_start("AETHNO", "Generando hipótesis y probes")
        probe = self.ethnography.suggest_probe(segment)
        if probe and probe.sensitive:
            has_approved = any(
                r.pid == event.pid and r.stage == "AETHNO" and r.status == ReviewStatus.approved
                for r in self.context.store.list_reviews()
            )
            if not has_approved:
                review = self.supervisor.open_review(
                    ReviewItem(
                        pid=event.pid,
                        stage="AETHNO",
                        reason="probe sensible requiere validación humana",
                        payload={**probe.model_dump(mode="json"), "event": event.model_dump(mode="json")},
                        required_role=ReviewRole.facilitator,
                    )
                )
                self.observability.report_end("AETHNO", state=AgentState.WAITING_REVIEW, task="Esperando aprobación de probe")
                return {"status": "review", "stage": "AETHNO", "review_id": review.review_id, "probe": probe.model_dump(mode="json")}
        self.observability.report_end("AETHNO")

        # 4. ACODE
        self.observability.report_start("ACODE", "Asignando códigos etnográficos")
        codes = self.coding.assign_codes(segment, probe)
        if any(code.requires_review for code in codes):
            self.supervisor.open_review(
                ReviewItem(
                    pid=event.pid,
                    stage="ACODE",
                    reason="códigos de baja confianza o generados por LLM requieren revisión",
                    payload={"codes": [c.model_dump(mode="json") for c in codes]},
                    required_role=ReviewRole.facilitator,
                )
            )
            self.observability.report_end("ACODE", state=AgentState.WAITING_REVIEW, task="Códigos bajo revisión")
        else:
            self.observability.report_end("ACODE")

        # 5. AMIND / 6. AFAIR / 7. APLAN / 8. AEXPL / 9. ASUP
        model = None
        fairness = None
        route = None
        curriculum_review = None

        if ConsentScope.graph_derivative in governance.allowed_scopes:
            # 5. AMIND
            self.observability.report_start("AMIND", "Actualizando modelo mental")
            model = self.mental.update_model(event.pid, codes)
            self.observability.report_end("AMIND")

            # 6. AFAIR
            self.observability.report_start("AFAIR", "Evaluando riesgos y equidad")
            fairness = self.fairness.evaluate(model)
            if fairness.decision == GateDecision.block:
                review = self.supervisor.open_review(
                    ReviewItem(
                        pid=event.pid,
                        stage="AFAIR",
                        reason="bloqueo por riesgo/equidad",
                        payload=fairness.model_dump(mode="json"),
                        required_role=ReviewRole.data_auditor,
                    )
                )
                self.observability.report_end("AFAIR", state=AgentState.ERROR, task="Bloqueado por riesgo")
                return {
                    "status": "blocked",
                    "stage": "AFAIR",
                    "review_id": review.review_id,
                    "mental_model": model.model_dump(mode="json"),
                    "fairness": fairness.model_dump(mode="json"),
                }
            if fairness.decision == GateDecision.review:
                self.supervisor.open_review(
                    ReviewItem(
                        pid=event.pid,
                        stage="AFAIR",
                        reason="alerta de riesgo/equidad o baja densidad",
                        payload=fairness.model_dump(mode="json"),
                        required_role=ReviewRole.data_auditor,
                    )
                )
                self.observability.report_end("AFAIR", state=AgentState.WAITING_REVIEW, task="Riesgo bajo revisión")
            else:
                self.observability.report_end("AFAIR")

            if ConsentScope.curriculum_derivative in governance.allowed_scopes:
                # 7. APLAN
                self.observability.report_start("APLAN", "Proponiendo ruta pedagógica")
                route = self.planning.propose_route(model, fairness=fairness)
                self.observability.report_end("APLAN")

                # 8. AEXPL
                self.observability.report_start("AEXPL", "Generando explicación curricular")
                route = self.explanation.explain(model, route)
                self.observability.report_end("AEXPL")

                # 9. ASUP (Curricular Review)
                self.observability.report_start("ASUP", "Abriendo revisión curricular")
                curriculum_review = self.supervisor.open_curricular_review(
                    pid=event.pid,
                    reason="toda ruta candidata que modifica M_curr requiere revisión humana",
                    payload=route.model_dump(mode="json"),
                    role=ReviewRole.curriculum_team,
                )
                self.observability.report_end("ASUP")

        # 10. ASYNC
        self.observability.report_start("ASYNC", "Sincronizando y persistiendo cambios")
        delta_id = self.persistence.persist_all(event, model, route)
        self.observability.report_end("ASYNC")

        return {
            "status": "ok" if (not fairness or fairness.decision == GateDecision.accept) else "ok_with_review",
            "delta_id": delta_id,
            "curriculum_review_id": curriculum_review.review_id if curriculum_review else None,
            "mental_model": model.model_dump(mode="json") if model else None,
            "route": route.model_dump(mode="json") if route else None,
            "fairness": fairness.model_dump(mode="json") if fairness else None,
        }
