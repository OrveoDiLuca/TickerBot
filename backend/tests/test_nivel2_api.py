"""Nivel 2: el endpoint /chat, con el orquestador simulado."""
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture
def api():
    # False: queremos ver el 500 que recibe el usuario, no la excepción de Python
    return TestClient(main.app, raise_server_exceptions=False)


def test_health(api):
    assert api.get("/health").json() == {"status": "ok"}


def test_chat_rechaza_mensaje_vacio(api):
    assert api.post("/chat", json={"message": "   "}).status_code == 400


def test_chat_devuelve_la_respuesta_y_pasa_el_historial(api, monkeypatch):
    doble = AsyncMock(return_value={
        "reply": "Apple está a $200",
        "ticker": "AAPL",
        "quote": {"c": 200, "d": 1.5, "dp": 0.7, "h": 205},
    })
    monkeypatch.setattr(main, "orchestrator", doble)
    historial = [{"role": "user", "content": "hola"}]

    r = api.post("/chat", json={"message": "precio de Apple", "history": historial})

    assert r.status_code == 200
    assert r.json()["reply"] == "Apple está a $200"
    assert r.json()["quote"] == {"c": 200, "d": 1.5, "dp": 0.7}
    assert r.json()["news"] == []
    doble.assert_awaited_once_with("precio de Apple", historial)


def test_chat_devuelve_500_si_algo_explota(api, monkeypatch):
    monkeypatch.setattr(main, "orchestrator", AsyncMock(side_effect=RuntimeError("Groq caído")))

    r = api.post("/chat", json={"message": "hola"})

    assert r.status_code == 500
    assert r.json() == {"detail": "Groq caído"}
