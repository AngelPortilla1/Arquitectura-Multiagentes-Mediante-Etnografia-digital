from __future__ import annotations

from typing import Any


class StubLLMClient:
    provider_name = "stub"

    def complete_json(self, task: str, payload: dict[str, Any]) -> dict[str, Any]:
        text = str(payload.get("normalized_text") or payload.get("text") or "").lower()
        if task == "probe":
            sensitive = any(token in text for token in ("deuda", "conflicto", "violencia", "ilegal"))
            return {
                "question": "¿Puede contar un caso concreto donde una recomendación automática le generó confianza o desconfianza?",
                "justification": "Probe prudente para profundizar en confianza, uso situado y límites percibidos.",
                "sensitive": sensitive,
                "uncertainty": 0.25,
            }
        if task == "codes":
            return {"codes": []}
        if task == "explanation":
            return {"explanation": ""}
        return {}
