from __future__ import annotations

from alfabetia_rural.agents.base import AgentContext
from alfabetia_rural.domain.enums import MemoryLayer
from alfabetia_rural.domain.models import AuditRecord, NormalizedSegment, ProbeSuggestion
from alfabetia_rural.llm.base import LLMClientProtocol


class EthnographyAgent:
    def __init__(self, context: AgentContext, llm: LLMClientProtocol):
        self.context = context
        self.llm = llm

    def suggest_probe(self, segment: NormalizedSegment) -> ProbeSuggestion | None:
        if segment.needs_review:
            return None
        try:
            data = self.llm.complete_json("probe", {"normalized_text": segment.normalized_text, "channel": segment.channel.value})
        except Exception as exc:
            data = {"justification": f"Fallback local por indisponibilidad de LLM: {type(exc).__name__}"}
        probe = ProbeSuggestion(
            question=data.get(
                "question",
                "¿Puede contar un caso concreto donde una recomendación automática le generó confianza o desconfianza?",
            ),
            justification=data.get("justification", "Probe prudente para ampliar evidencia contextual."),
            sensitive=bool(data.get("sensitive", False)),
            uncertainty=float(data.get("uncertainty", 0.25)),
        )
        self.context.store.append_audit(
            AuditRecord(
                agent="AETHNO",
                pid=segment.pid,
                sid=segment.sid,
                action="suggest_probe",
                memory_layer=MemoryLayer.semantic,
                payload={**probe.model_dump(mode="json"), "llm_provider": self.llm.provider_name},
            )
        )
        return probe
