"""Respuestas HTTP locales para practicar con el SDK y el parser reales."""

import json
import re

import httpx

CATALOGO = (
    "FastAPI", "Redis", "PostgreSQL", "Python", "Docker", "Kubernetes", "MongoDB",
    "MySQL", "Kafka", "Nginx", "Java", "Spring Boot", "Node.js", "React", "AWS",
    "LangChain", "LangGraph", "Traefik", "Consul", "Django", "RabbitMQ", "Flask",
)
PATRON = re.compile(r"\b(?:" + "|".join(map(re.escape, CATALOGO)) + r")\b", re.I)
NOMBRES = {nombre.lower(): nombre for nombre in CATALOGO}


def extraer_localmente(texto: str) -> dict:
    """Aproximación por palabras clave. Solo sirve como demostración."""
    tecnologias = [NOMBRES[n.lower()] for n in PATRON.findall(texto)]
    if re.search(r"caída total|fuera de servicio|pérdida de datos|indisponible", texto, re.I):
        nivel = "alta"
    elif re.search(r"demora|latencia|lentitud|timeout|intermitente|error", texto, re.I):
        nivel = "media"
    else:
        nivel = "baja"
    resumen = " ".join(texto.split())
    if len(resumen) > 200:
        resumen = resumen[:197].rstrip() + "..."
    return {
        "tecnologias": tecnologias,
        "nivel_de_criticidad": nivel,
        "resumen_tecnico": resumen,
    }


def respuesta_http(contenido: str, motivo: str = "stop") -> httpx.Response:
    return httpx.Response(200, json={
        "id": "chatcmpl-local",
        "object": "chat.completion",
        "model": "mock",
        "created": 0,
        "choices": [{
            "index": 0,
            "finish_reason": motivo,
            "message": {"role": "assistant", "content": contenido},
        }],
    })


def transporte_local(stress: bool = False) -> httpx.MockTransport:
    # Cada ejecución tiene su propia secuencia, incluso si llegan consultas simultáneas.
    fallos = iter(['{"tecnologias": [', '{"tecnologias": ["Redis"]}'] if stress else [])

    def responder(request: httpx.Request) -> httpx.Response:
        fallo = next(fallos, None)
        if fallo is not None:
            return respuesta_http(fallo)
        texto = json.loads(request.content)["messages"][-1]["content"]
        return respuesta_http(json.dumps(extraer_localmente(texto), ensure_ascii=False))

    return httpx.MockTransport(responder)
