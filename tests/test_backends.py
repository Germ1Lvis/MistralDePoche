import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mistraldepoche import backends, config


class FakeResponse:
    def __init__(self, lines, status_code=200, text=""):
        self._lines = lines
        self.status_code = status_code
        self.text = text

    def iter_lines(self, decode_unicode=True):
        return iter(self._lines)


def test_chat_mistral_streams_and_accumulates(monkeypatch):
    chunks = [
        'data: ' + json.dumps({"choices": [{"delta": {"content": "Bon"}}]}),
        'data: ' + json.dumps({"choices": [{"delta": {"content": "jour"}}]}),
        "data: ",
    ]
    captured = []

    def fake_post(url, headers, json, stream, timeout):
        assert json["stream"] is True
        assert headers["Authorization"].startswith("Bearer ")
        return FakeResponse(chunks)

    monkeypatch.setattr(backends.requests, "post", fake_post)
    monkeypatch.setenv("MISTRAL_API_KEY", "k")
    cfg = config.DEFAULT_CONFIG
    result = backends.chat_mistral(
        cfg, "mistral-small-latest", [{"role": "user", "content": "salut"}],
        on_chunk=captured.append,
    )
    assert result == "Bonjour"
    assert captured == ["Bon", "jour"]


def test_chat_mistral_without_key(monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    with pytest.raises(backends.BackendError) as excinfo:
        backends.chat_mistral(config.DEFAULT_CONFIG, "m", [])
    assert "Clé API Mistral absente" in str(excinfo.value)


def test_chat_ollama_ndjson_stream(monkeypatch):
    lines = [
        json.dumps({"message": {"content": "Sa"}}),
        json.dumps({"message": {"content": "lut"}}),
    ]
    captured = []

    def fake_post(url, headers, json, stream, timeout):
        assert url.endswith("/api/chat")
        assert json["model"] == "mistral:7b"
        return FakeResponse(lines)

    monkeypatch.setattr(backends.requests, "post", fake_post)
    result = backends.chat_ollama(
        config.DEFAULT_CONFIG, "mistral:7b", [{"role": "user", "content": "yo"}],
        on_chunk=captured.append,
    )
    assert result == "Salut"
    assert captured == ["Sa", "lut"]


def test_http_error_raises_backend_error(monkeypatch):
    fake = FakeResponse([], status_code=404, text="not found")

    def fake_post(*args, **kwargs):
        return fake

    monkeypatch.setattr(backends.requests, "post", fake_post)
    with pytest.raises(backends.BackendError) as excinfo:
        backends.chat_ollama(config.DEFAULT_CONFIG, "m", [])
    assert "404" in str(excinfo.value)


def test_chat_dispatch_unknown_backend():
    with pytest.raises(backends.BackendError):
        backends.chat("nonsense", config.DEFAULT_CONFIG, "m", [])


def test_connection_error_raises_backend_error(monkeypatch):
    import requests

    def fake_post(*args, **kwargs):
        raise requests.ConnectionError("connection refused")

    monkeypatch.setattr(backends.requests, "post", fake_post)
    with pytest.raises(backends.BackendError) as excinfo:
        backends.chat_ollama(config.DEFAULT_CONFIG, "m", [], timeout=1)
    assert "Connexion impossible" in str(excinfo.value)


def test_strip_images_removes_images_field():
    """Garde-fou cadrage local-first : les images ne partent jamais en cloud."""
    from mistraldepoche.backends import strip_images

    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "Q", "images": ["abc123"]},
    ]
    stripped = strip_images(messages)
    assert stripped[1] == {"role": "user", "content": "Q"}, (
        "le champ images doit etre retire avant tout envoi cloud"
    )
    assert "images" not in stripped[0]
    assert messages[1]["images"] == ["abc123"], "la liste d'origine n'est pas modifiee"
