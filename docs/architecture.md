# Arquitectura de Agentes — AlfabetIA Rural

> Documento índice de la arquitectura del sistema multiagente. El detalle técnico y los diagramas editables de la línea base se encuentran en [ARQUITECTURA.md](./ARQUITECTURA.md) y en los archivos `.excalidraw` de esta carpeta.

## Agentes principales
- **AGOV (Compuerta de consentimiento):** verifica consentimiento y gobernanza antes de procesar relatos.
- **AETHNO (Agente etnográfico):** conduce el diálogo etnográfico y construye modelos mentales del participante.
- **ACODE (Agente de codificación):** codifica y estructura hallazgos según el codebook curricular.
- **AEXPL (Agente explorador / curricular):** propone rutas pedagógicas sujetas a revisión humana (*human-in-the-loop*).

## Principios arquitectónicos (línea base v0.3.0)
- Núcleo determinista separado de los adaptadores LLM (cliente local Ollama / cliente nube / stub).
- Contratos estrictos con Pydantic.
- Auditoría con *hash-chain* en SQLite.

*(Este documento se irá actualizando en cada fase conforme avancen los ADRs en `docs/adr/`.)*
