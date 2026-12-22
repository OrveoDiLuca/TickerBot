"""Nivel 2: Finnhub y Yahoo simulados."""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from services import agent, finnhub, yfinance_service as yfs


@pytest.fixture
def finnhub_responde(monkeypatch):
    """Devuelve una función para decidir qué JSON (y código HTTP) contesta Finnhub."""
    cliente_real = httpx.AsyncClient

    def configurar(datos, status=200):
        transporte = httpx.MockTransport(lambda request: httpx.Response(status, json=datos))
        monkeypatch.setattr(httpx, "AsyncClient", lambda: cliente_real(transport=transporte))

    return configurar


# --- Finnhub ---

async def test_quote_con_precio_cero_es_ticker_invalido(finnhub_responde):
    finnhub_responde({"c": 0})

    with pytest.raises(ValueError):
        await finnhub.get_stock_quote("NOEXISTE")


async def test_quote_propaga_error_http(finnhub_responde):
    finnhub_responde({}, status=429)

    with pytest.raises(httpx.HTTPStatusError):
        await finnhub.get_stock_quote("AAPL")


@pytest.mark.parametrize("resultados, esperado", [
    # la coincidencia exacta gana aunque no sea la primera
    ([{"symbol": "AAPL.MX", "type": "Common Stock"}, {"symbol": "AAPL", "type": "Common Stock"}], "AAPL"),
    # sin coincidencia exacta, una acción gana a un ETF
    ([{"symbol": "FONDO", "type": "ETP"}, {"symbol": "ACCION", "type": "Common Stock"}], "ACCION"),
    ([], None),
])
async def test_search_symbol_prioridades(finnhub_responde, resultados, esperado):
    finnhub_responde({"result": resultados})

    assert await finnhub.search_symbol("aapl") == esperado


async def test_news_descarta_noticias_sin_titular(finnhub_responde):
    finnhub_responde([{"headline": ""}, {"headline": "Apple sube"}])

    noticias = await finnhub.get_company_news("AAPL")

    assert [n["headline"] for n in noticias] == ["Apple sube"]


# --- data_agent ---

async def test_data_agent_responde_aunque_fallen_noticias_y_perfil(monkeypatch):
    monkeypatch.setattr(agent, "extract_ticker", AsyncMock(return_value="oro"))
    monkeypatch.setattr(agent, "get_stock_candles", lambda t: None)
    monkeypatch.setattr(agent, "get_company_news", AsyncMock(side_effect=RuntimeError))
    monkeypatch.setattr(agent, "get_company_profile", AsyncMock(side_effect=ValueError))
    monkeypatch.setattr(agent, "get_stock_quote", AsyncMock(return_value={"c": 300}))
    monkeypatch.setattr(agent, "generate_reply", AsyncMock(return_value="El oro está a $300"))

    resultado = await agent.data_agent("¿a cuánto está el oro?")

    assert resultado["ticker"] == "GLD"
    assert resultado["quote"] == {"c": 300}
    assert resultado["news"] == []
    assert resultado["name"] is None


# --- Yahoo con respaldo de Finnhub ---

def yahoo_devuelve(monkeypatch, info):
    monkeypatch.setattr(yfs.yf, "Ticker", lambda t: SimpleNamespace(info=info, financials=None))


def test_si_yahoo_esta_bloqueado_usa_finnhub(monkeypatch):
    class TickerBloqueado:
        financials = None

        @property
        def info(self):
            raise RuntimeError("Yahoo bloqueó la IP")

    monkeypatch.setattr(yfs.yf, "Ticker", lambda t: TickerBloqueado())
    monkeypatch.setattr(yfs, "_finnhub_fallback", lambda t: {"grossMargins": 0.45, "totalRevenue": 4e11})

    resultado = yfs.get_fundamentals("AAPL")

    assert "Margen bruto: 45.00%" in resultado["summary"]
    assert "Ingresos totales (TTM): $400.00B" in resultado["summary"]


def test_finnhub_solo_rellena_huecos(monkeypatch):
    yahoo_devuelve(monkeypatch, {"grossMargins": 0.45})
    monkeypatch.setattr(yfs, "_finnhub_fallback", lambda t: {"grossMargins": 0.99, "totalRevenue": 4e11})

    raw = yfs.get_fundamentals("AAPL")["raw"]

    assert raw["grossMargins"] == 0.45
    assert raw["totalRevenue"] == 4e11


def test_si_yahoo_responde_no_se_llama_a_finnhub(monkeypatch):
    yahoo_devuelve(monkeypatch, {"grossMargins": 0.45, "totalRevenue": 4e11})

    def no_llamar(ticker):
        pytest.fail("No debía llamar a Finnhub")

    monkeypatch.setattr(yfs, "_finnhub_fallback", no_llamar)

    yfs.get_fundamentals("AAPL")


def test_fallback_convierte_unidades(monkeypatch):
    metricas = {
        "marketCapitalization": 1000,  # Finnhub lo da en millones
        "grossMarginTTM": 45,          # Finnhub lo da en %
        "pbQuarterly": 2,
        "totalDebt/totalEquityQuarterly": 0.5,
    }
    respuesta = httpx.Response(200, json={"metric": metricas}, request=httpx.Request("GET", "http://x"))
    monkeypatch.setattr(yfs.httpx, "get", lambda *a, **k: respuesta)

    datos = yfs._finnhub_fallback("AAPL")

    assert datos["marketCap"] == 1e9
    assert datos["grossMargins"] == 0.45
    assert datos["totalDebt"] == 2.5e8  # patrimonio = 1e9 / 2; deuda = la mitad
    assert datos["ebitda"] is None      # sin datos no inventa un número


def test_fallback_devuelve_vacio_si_finnhub_falla(monkeypatch):
    def falla(*args, **kwargs):
        raise httpx.ConnectError("sin conexión")

    monkeypatch.setattr(yfs.httpx, "get", falla)

    assert yfs._finnhub_fallback("AAPL") == {}
