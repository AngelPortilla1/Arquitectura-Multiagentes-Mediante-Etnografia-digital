import json
from typing import Any

import httpx

from alfabetia_rural.llm.base import LLMClientProtocol


class CloudLLMClient(LLMClientProtocol):
    provider_name = "cloud_api"

    def __init__(self, base_url: str, api_key: str, model: str, timeout_s: float = 120.0):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_s = timeout_s

    def complete_json(self, task: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        
        prompt = self._build_prompt(task, payload)
        
        # Solicitamos respuesta en JSON con instrucciones en español
        data = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": "Eres un asistente experto para el sistema AlfabetIA Rural. Debes responder estrictamente con un objeto JSON válido, en idioma ESPAÑOL. No inventes evidencia primaria y marca las inferencias explícitamente. No envuelvas el JSON en formato Markdown (sin ```json), retorna únicamente el JSON en texto plano.",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.3,
        }

        try:
            with httpx.Client(timeout=self.timeout_s) as client:
                response = client.post(url, headers=headers, json=data)
                response.raise_for_status()
                
                resp_data = response.json()
                content = resp_data["choices"][0]["message"]["content"]
                
                # Limpiar posible formato markdown si el modelo aún lo agrega
                content = content.strip()
                if content.startswith("```json"):
                    content = content[7:]
                if content.startswith("```"):
                    content = content[3:]
                if content.endswith("```"):
                    content = content[:-3]
                    
                return json.loads(content.strip())
        except Exception as e:
            # Estado de fallback en caso de error
            return {
                "error": str(e),
                "status": "failed",
                "message": f"Falló la inferencia con API compatible: {e}"
            }

    def _build_prompt(self, task: str, payload: dict[str, Any]) -> str:
        if task == "probe":
            return (
                "Tarea: proponer una pregunta etnográfica prudente de seguimiento.\n"
                "Salida esperada: {\"question\": str, \"justification\": str, \"sensitive\": bool, \"uncertainty\": float}.\n"
                f"Segmento: {payload.get('normalized_text','')}"
            )
        if task == "codes":
            return (
                "Tarea: sugerir códigos cualitativos desde el codebook permitido.\n"
                "Salida esperada: {\"codes\": [{\"code\": str, \"confidence\": float, \"evidence_quote\": str, \"requires_review\": bool}]}.\n"
                f"Payload: {json.dumps(payload, ensure_ascii=False)}"
            )
        if task == "explanation":
            return (
                "Tarea: redactar una explicación breve, trazable y no técnica de una ruta pedagógica candidata.\n"
                "Salida esperada: {\"explanation\": str}.\n"
                f"Payload: {json.dumps(payload, ensure_ascii=False)}"
            )
        return f"Tarea: {task}\nDatos: {json.dumps(payload, ensure_ascii=False)}"
