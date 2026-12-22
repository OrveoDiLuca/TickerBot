"""Búsqueda en el 10-K: los vectores se guardan en disco y se leen tras reiniciar."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from services import vector_store
from services.vector_store import LightweightEmbeddingFunction

BACKEND = Path(__file__).parent.parent


def test_el_mismo_texto_da_el_mismo_vector_en_otro_proceso():
    """Con hash() fallaba: Python lo cambia en cada arranque."""
    codigo = (
        "import json; from services.vector_store import LightweightEmbeddingFunction as E;"
        "print(json.dumps([float(x) for x in E()(['revenue risk'])[0]]))"
    )
    otro_proceso = subprocess.run(
        [sys.executable, "-c", codigo],
        cwd=BACKEND,
        env={**os.environ, "PYTHONHASHSEED": "1"},
        capture_output=True, text=True, check=True,
    )

    aqui = [float(x) for x in LightweightEmbeddingFunction()(["revenue risk"])[0]]

    assert json.loads(otro_proceso.stdout) == pytest.approx(aqui)


@pytest.fixture
def chroma_temporal(monkeypatch, tmp_path):
    monkeypatch.setattr(vector_store, "CHROMA_DIR", tmp_path)
    monkeypatch.setattr(vector_store, "_client", None)


def test_encuentra_el_trozo_relevante(chroma_temporal):
    texto = " ".join(["iphone sales"] * 250 + ["lawsuit litigation"] * 250)
    vector_store.ingest_10k("TEST", texto)

    resultado = vector_store.query_10k("TEST", "litigation", n_results=1)

    assert "litigation" in resultado[0]["text"]


def test_no_reutiliza_vectores_guardados_con_el_hash_antiguo(chroma_temporal):
    antigua = vector_store._get_client().create_collection(
        "10k_test", embedding_function=LightweightEmbeddingFunction()
    )
    antigua.add(ids=["viejo"], documents=["texto viejo"])

    vector_store.ingest_10k("TEST", "texto nuevo")

    assert vector_store.query_10k("TEST", "texto", n_results=1)[0]["text"] == "texto nuevo"
