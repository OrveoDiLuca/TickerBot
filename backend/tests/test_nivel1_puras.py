"""Nivel 1: funciones que no dependen de nada externo."""
import pytest

from services import functios, sec
from services.functios import llm_opts, resolve_ticker_alias, trim_history
from services.orchestrator import _is_pending_ideas, _is_pending_recommendation
from services.vector_store import chunk_text


# --- trim_history ---

def test_trim_history_deja_solo_los_ultimos_6():
    historial = [{"role": "user", "content": f"mensaje {i}"} for i in range(10)]

    resultado = trim_history(historial)

    assert [m["content"] for m in resultado] == [f"mensaje {i}" for i in range(4, 10)]


def test_trim_history_recorta_mensajes_largos():
    resultado = trim_history([{"role": "user", "content": "a" * 5000}])

    assert len(resultado[0]["content"]) == 1500


def test_trim_history_descarta_mensajes_vacios():
    historial = [{"role": "user", "content": ""}, {"role": "user", "content": "hola"}]

    assert trim_history(historial) == [{"role": "user", "content": "hola"}]


# --- resolve_ticker_alias ---

# parametrize ejecuta el mismo test una vez por cada fila
@pytest.mark.parametrize("texto, esperado", [
    ("oro", "GLD"),
    ("  Petróleo ", "USO"),
    ("S&P 500", "VOO"),
    ("Apple", None),
    ("", None),
    (None, None),
])
def test_resolve_ticker_alias(texto, esperado):
    assert resolve_ticker_alias(texto) == esperado


# --- llm_opts ---

@pytest.mark.parametrize("modelo, esperado", [
    ("openai/gpt-oss-120b", {"max_tokens": 612, "reasoning_effort": "low"}),
    ("qwen/qwen3", {"max_tokens": 100, "reasoning_effort": "none"}),
    ("otro-modelo", {"max_tokens": 100}),
])
def test_llm_opts_segun_modelo(monkeypatch, modelo, esperado):
    monkeypatch.setattr(functios, "MODEL", modelo)

    assert llm_opts(100) == esperado


# --- chunk_text ---

def test_chunk_text_solapa_los_trozos():
    texto = " ".join(str(i) for i in range(10))

    trozos = chunk_text(texto, chunk_size=6, overlap=2)

    assert trozos == ["0 1 2 3 4 5", "4 5 6 7 8 9", "8 9"]


def test_chunk_text_vacio():
    assert chunk_text("") == []


# --- detección de preguntas pendientes ---

def test_sin_historial_no_hay_nada_pendiente():
    assert not _is_pending_ideas([])
    assert not _is_pending_recommendation([])


def test_solo_cuenta_el_ultimo_mensaje_del_bot():
    historial = [
        {"role": "assistant", "content": "¿cuál es tu perfil como inversor?"},
        {"role": "user", "content": "agresivo"},
        {"role": "assistant", "content": "Aquí tienes tu recomendación."},
    ]

    assert not _is_pending_recommendation(historial)


# --- parse_10k (tmp_path es una carpeta temporal que crea pytest) ---

def test_parse_10k_limpia_html_e_ignora_anexos(monkeypatch, tmp_path):
    carpeta = tmp_path / "sec-edgar-filings" / "AAPL" / "10-K" / "0001"
    carpeta.mkdir(parents=True)
    (carpeta / "full-submission.txt").write_text(
        "<DOCUMENT><html><body>"
        "<ix:header>metadatos ocultos</ix:header>"
        "<script>codigo()</script>"
        "<p>Apple   vende iPhones</p>"
        "</body></html></DOCUMENT>"
        "<DOCUMENT>anexo gigante</DOCUMENT>",
        encoding="utf-8",
    )
    monkeypatch.setattr(sec, "FILINGS_DIR", tmp_path)

    assert sec.parse_10k("AAPL") == "Apple vende iPhones"


def test_parse_10k_sin_archivo_devuelve_none(monkeypatch, tmp_path):
    monkeypatch.setattr(sec, "FILINGS_DIR", tmp_path)

    assert sec.parse_10k("AAPL") is None
