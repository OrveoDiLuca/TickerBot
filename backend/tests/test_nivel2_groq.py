"""Nivel 2: qué hace nuestro código según lo que conteste Groq (simulado)."""
from unittest.mock import AsyncMock, MagicMock

import pytest

from conftest import respuesta_groq
from services import agent, orchestrator as orq
from services.functios import extract_risk_profile, extract_ticker


def cliente_async(texto):
    cliente = MagicMock()
    cliente.chat.completions.create = AsyncMock(return_value=respuesta_groq(texto))
    return cliente


# --- clasificador ---

@pytest.mark.parametrize("respuesta, esperado", [
    ("DATA", "DATA"),
    (" ideas\n", "IDEAS"),
    ("Creo que es DATA", "UNKNOWN"),
    ("", "UNKNOWN"),
])
def test_classify_mssg(monkeypatch, respuesta, esperado):
    groq = MagicMock()
    groq.return_value.chat.completions.create.return_value = respuesta_groq(respuesta)
    monkeypatch.setattr(orq, "Groq", groq)

    assert orq.classify_mssg("hola") == esperado


# --- extracción de JSON ---

@pytest.mark.parametrize("respuesta, esperado", [
    ('{"query": "Apple"}', "Apple"),
    ('{"query": null}', None),
    ('{"query": "App', None),  # JSON cortado
    (None, None),
])
async def test_extract_ticker(respuesta, esperado):
    assert await extract_ticker(cliente_async(respuesta), "mensaje") == esperado


@pytest.mark.parametrize("respuesta, esperado", [
    ('{"risk_profile": "AGGRESSIVE"}', "AGGRESSIVE"),
    ("esto no es JSON", None),
])
async def test_extract_risk_profile(respuesta, esperado):
    historial = [{"role": "user", "content": "soy agresivo"}]

    assert await extract_risk_profile(cliente_async(respuesta), historial) == esperado


async def test_extract_risk_profile_no_envia_los_mensajes_del_bot():
    cliente = cliente_async('{"risk_profile": null}')
    historial = [
        {"role": "assistant", "content": "análisis larguísimo"},
        {"role": "user", "content": "soy moderado"},
    ]

    await extract_risk_profile(cliente, historial)

    enviado = cliente.chat.completions.create.call_args.kwargs["messages"][1]["content"]
    assert enviado == "- soy moderado"


# --- orquestador ---

AGENTES = ["data_agent", "fundamental_agent", "recommendation_agent", "ideas_agent"]


@pytest.fixture
def agentes(monkeypatch):
    """Cambia los 4 agentes por dobles que devuelven su propio nombre."""
    for nombre in AGENTES:
        monkeypatch.setattr(orq, nombre, AsyncMock(return_value=nombre))


@pytest.mark.parametrize("intencion, agente", [
    ("DATA", "data_agent"),
    ("FUNDAMENTAL", "fundamental_agent"),
    ("RECOMMENDATION", "recommendation_agent"),
    ("IDEAS", "ideas_agent"),
])
async def test_orchestrator_llama_al_agente_correcto(monkeypatch, agentes, intencion, agente):
    monkeypatch.setattr(orq, "classify_mssg", lambda m: intencion)

    assert await orq.orchestrator("mensaje") == agente


async def test_orchestrator_rechaza_lo_que_no_es_financiero(monkeypatch, agentes):
    monkeypatch.setattr(orq, "classify_mssg", lambda m: "UNKNOWN")

    resultado = await orq.orchestrator("cuéntame un chiste")

    assert "Solo puedo ayudarte" in resultado["reply"]


@pytest.mark.parametrize("nombre", ["recommendation_agent", "ideas_agent"])
async def test_responder_el_perfil_retoma_la_conversacion(monkeypatch, nombre):
    """
    El orquestador reconoce la pregunta del perfil buscando frases en su texto.
    Usamos la pregunta real del agente: si alguien la reescribe, este test avisa.
    """
    monkeypatch.setattr(agent, "extract_ticker", AsyncMock(return_value="AAPL"))
    monkeypatch.setattr(agent, "extract_risk_profile", AsyncMock(return_value=None))
    monkeypatch.setattr(agent, "search_symbol", AsyncMock(return_value="AAPL"))
    pregunta = await getattr(agent, nombre)("¿qué compro?")

    for n in AGENTES:
        monkeypatch.setattr(orq, n, AsyncMock(return_value=n))
    monkeypatch.setattr(orq, "classify_mssg", lambda m: "UNKNOWN")
    historial = [{"role": "assistant", "content": pregunta["reply"]}]

    assert await orq.orchestrator("agresivo", historial) == nombre
