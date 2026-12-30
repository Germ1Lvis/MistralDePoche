import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests
from mistraldepoche.ollama_models import fetch_installed_models


class _FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload


def test_fetch_installed_models_sorted_with_sizes(monkeypatch):
    """GET /api/tags : noms triés, tailles converties en Go arrondies."""
    payload = {
        "models": [
            {"name": "zeta:7b", "size": 2 * 1024 ** 3},
            {"name": "alpha:1b", "size": int(0.5 * 1024 ** 3)},
            {"name": "", "size": 123},
        ]
    }
    monkeypatch.setattr(requests, "get", lambda url, timeout: _FakeResponse(payload=payload))
    models, error = fetch_installed_models({})
    assert error == ""
    assert [m["name"] for m in models] == ["alpha:1b", "zeta:7b"], (
        "les modèles doivent etre tries par nom, les entrées sans nom ignorées"
    )
    assert models[0]["size_gb"] == 0.5
    assert models[1]["size_gb"] == 2.0


def test_fetch_installed_models_base_url_rstripped(monkeypatch):
    """Le / final de ollama_base_url ne doit pas doubler le chemin."""
    seen = {}

    def fake_get(url, timeout):
        seen["url"] = url
        return _FakeResponse(payload={"models": []})

    monkeypatch.setattr(requests, "get", fake_get)
    fetch_installed_models({"ollama_base_url": "http://localhost:11434/"})
    assert seen["url"] == "http://localhost:11434/api/tags"


def test_fetch_installed_models_http_error(monkeypatch):
    monkeypatch.setattr(
        requests, "get", lambda url, timeout: _FakeResponse(status_code=404)
    )
    models, error = fetch_installed_models({})
    assert models == []
    assert "404" in error


def test_fetch_installed_models_server_down(monkeypatch):
    """Serveur absent : message d'erreur, pas d'exception (le panneau
    affiche « Ollama ne répond pas »)."""
    def boom(url, timeout):
        raise requests.ConnectionError("refusé")

    monkeypatch.setattr(requests, "get", boom)
    models, error = fetch_installed_models({})
    assert models == []
    assert "indisponible" in error


def test_fetch_installed_models_bad_json(monkeypatch):
    class BadJsonResponse(_FakeResponse):
        def json(self):
            raise ValueError("pas du JSON")

    monkeypatch.setattr(requests, "get", lambda url, timeout: BadJsonResponse())
    models, error = fetch_installed_models({})
    assert models == []
    assert "indisponible" in error, "un JSON invalide doit donner un message, pas un crash"
