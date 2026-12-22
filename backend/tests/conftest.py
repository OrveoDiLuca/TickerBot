"""Piezas compartidas por todos los tests (pytest carga este archivo solo)."""
import os
import socket
from types import SimpleNamespace

import pytest

# Claves falsas, puestas antes de importar la app: load_dotenv() no pisa las que ya existen.
os.environ["GROQ_API_KEY"] = "test"
os.environ["FINNHUB_API_KEY"] = "test"


@pytest.fixture(autouse=True)
def sin_internet(monkeypatch):
    """Si un test olvida simular una API, falla en vez de llamar a la real."""
    def bloqueado(*args, **kwargs):
        raise RuntimeError("Un test intentó conectarse a internet: falta un mock")

    monkeypatch.setattr(socket.socket, "connect", bloqueado)
    monkeypatch.setattr(socket.socket, "connect_ex", bloqueado)
    monkeypatch.setattr(socket, "getaddrinfo", bloqueado)


def respuesta_groq(texto):
    """Imita la forma de la respuesta de Groq: response.choices[0].message.content"""
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=texto))])
