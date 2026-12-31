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


# --- V1.2 S5 (ADR-10) : keep_alive Ollama ---


def test_ollama_keep_alive_payload_values():
    """S5 : menu 5 min / 30 min / toujours ; -1 = garder toujours."""
    assert backends.ollama_keep_alive({}) == "5m", "défaut : 5 minutes"
    assert backends.ollama_keep_alive({"keep_alive": "30m"}) == "30m"
    assert backends.ollama_keep_alive({"keep_alive": "always"}) == -1
    assert backends.ollama_keep_alive({"keep_alive": "nimporte"}) is None, (
        "valeur inconnue : None, Ollama applique son propre défaut"
    )


def test_chat_ollama_payload_contains_keep_alive(monkeypatch):
    """S5 : le payload /api/chat embarque keep_alive (le modèle reste
    chargé en RAM entre deux questions, réponse plus rapide au 2e message)."""
    captured = {}

    def fake_post_stream(url, headers, payload, timeout=None):
        captured["payload"] = payload
        return FakeResponse([], status_code=200)

    monkeypatch.setattr(backends, "_post_stream", fake_post_stream)
    backends.chat_ollama(
        config={"keep_alive": "always"}, model="gemma3:1b", messages=[]
    )
    assert captured["payload"]["keep_alive"] == -1
    backends.chat_ollama(config={"keep_alive": "30m"}, model="gemma3:1b", messages=[])
    assert captured["payload"]["keep_alive"] == "30m"


# --- V1.3 retour terrain 31/12 (ADR-18) : délai local 30 minutes ---


def test_chat_ollama_timeout_default_is_30_minutes():
    """Retour terrain 31/12 : read timeout=300 s (5 min, codé en dur)
    coupait les réponses Ollama lentes (question avec un contexte pdf :
    aucun token émis pendant tout le préfill) avec « Read timed out
    (read timeout=300.0) », alors que les questions courtes passaient.
    Le délai de lecture local passe à 30 minutes ; le réglage keep_alive
    (rétention du modèle en RAM) est un autre paramètre, appliqué lui
    correctement, il ne contrôle pas ce délai."""
    import inspect

    default = inspect.signature(backends.chat_ollama).parameters["timeout"].default
    assert default == 1800.0, "le délai de lecture local doit être 30 minutes"
    assert backends.OLLAMA_TIMEOUT == 1800.0


# --- V1.2 S7 (décision Germain 31/12) : vision cloud validée explicitement ---


class FakeJsonResponse:
    def __init__(self, data, status_code=200, text=""):
        self._data = data
        self.status_code = status_code
        self.text = text

    def json(self):
        return self._data


def test_chat_mistral_vision_builds_multimodal_payload(monkeypatch):
    """S7 : le payload vision cloud est multimodal (texte + image_url en
    data URI base64 PNG), SANS streaming, et la réponse non-streamée est
    lue depuis choices[0].message.content."""
    captured = {}

    def fake_post(url, headers, json, timeout):
        captured["url"] = url
        captured["headers"] = headers
        captured["payload"] = json
        return FakeJsonResponse(
            {"choices": [{"message": {"content": "Un chat noir dort."}}]}
        )

    monkeypatch.setattr(backends.requests, "post", fake_post)
    monkeypatch.setenv("MISTRAL_API_KEY", "k")
    cfg = config.DEFAULT_CONFIG
    result = backends.chat_mistral_vision(
        cfg, "mistral-small-latest", "Décris cette image.", ["QUJD"]
    )
    assert result == "Un chat noir dort."
    payload = captured["payload"]
    assert payload["stream"] is False, "vision cloud : pas de streaming"
    content = payload["messages"][0]["content"]
    assert content[0] == {"type": "text", "text": "Décris cette image."}
    assert content[1]["image_url"]["url"] == "data:image/png;base64,QUJD", (
        "l'image part en data URI PNG base64"
    )
    assert captured["url"].endswith("/chat/completions")


def test_chat_mistral_vision_without_key(monkeypatch):
    """S7 : vision cloud sans clé API = BackendError explicite (jamais
    d'envoi silencieux)."""
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    cfg = config.DEFAULT_CONFIG
    with pytest.raises(backends.BackendError):
        backends.chat_mistral_vision(cfg, "mistral-small-latest", "?", ["QUJD"])


def test_chat_mistral_vision_http_error(monkeypatch):
    """S7 : erreur HTTP remontée en BackendError avec le code."""
    monkeypatch.setenv("MISTRAL_API_KEY", "k")

    def fake_post(url, headers, json, timeout):
        return FakeJsonResponse({}, status_code=401, text="unauthorized")

    monkeypatch.setattr(backends.requests, "post", fake_post)
    with pytest.raises(backends.BackendError) as excinfo:
        backends.chat_mistral_vision(
            config.DEFAULT_CONFIG, "mistral-small-latest", "?", ["QUJD"]
        )
    assert "401" in str(excinfo.value)


# --- V1.3 S3 (décision Germain 31/12) : quota API depuis les en-têtes ---

def test_extract_quota_reads_ratelimit_headers():
    """S3 (retour terrain 31/12) : le quota se lit dans TOUS les en-têtes
    x-ratelimit-remaining-<suffixe>. Le suffixe (métrique + fenêtre)
    varie selon le plan : observé en réel = « tokens-minute » ; la doc
    mentionne aussi per second / per month. La lecture est générique :
    chaque en-tête lisible devient {'<suffixe>': int} ; illisible =
    clé omise, jamais d'erreur."""
    headers = {
        "x-ratelimit-remaining-tokens-minute": "499979",
        "x-ratelimit-remaining-requests-minute": "41",
    }
    assert backends.extract_quota(headers) == {
        "tokens-minute": 499979, "requests-minute": 41,
    }, "clé = suffixe complet de l'en-tête"
    assert backends.extract_quota({}) == {}, "pas d'en-têtes = dict vide"
    assert backends.extract_quota(
        {"x-ratelimit-remaining-tokens-minute": "abc"}
    ) == {}, "valeur illisible = clé omise"
    partial = backends.extract_quota(
        {"x-ratelimit-remaining-tokens-minute": "7"}
    )
    assert partial == {"tokens-minute": 7}, "un seul en-tête présent suffit"
    # En-têtes liés au quota mais sans « remaining » : ignorés
    assert backends.extract_quota({
        "x-ratelimit-limit-tokens-minute": "500000",
        "x-ratelimit-tokens-query-cost": "21",
        "content-type": "application/json",
    }) == {}, "seuls les en-têtes remaining-* sont lus"


def test_chat_mistral_fills_quota_out(monkeypatch):
    """S3 : chat_mistral remplit quota_out depuis les en-têtes de la
    réponse (les en-têtes arrivent avant le corps en streaming)."""
    chunks = [
        'data: ' + json.dumps({"choices": [{"delta": {"content": "Ok"}}]}),
        "data: ",
    ]

    def fake_post(url, headers, json, stream, timeout):
        response = FakeResponse(chunks)
        response.headers = {
            "x-ratelimit-remaining-requests-minute": "12",
            "x-ratelimit-remaining-tokens-minute": "98765",
        }
        return response

    monkeypatch.setattr(backends.requests, "post", fake_post)
    monkeypatch.setenv("MISTRAL_API_KEY", "k")
    quota = {}
    result = backends.chat_mistral(
        config.DEFAULT_CONFIG, "m", [{"role": "user", "content": "q"}],
        quota_out=quota,
    )
    assert result == "Ok"
    assert quota == {"requests-minute": 12, "tokens-minute": 98765}


def test_chat_mistral_vision_fills_quota_out(monkeypatch):
    """S3 : la vision cloud remplit aussi quota_out (chemin non streamé)."""

    def fake_post(url, headers, json, timeout):
        response = FakeJsonResponse({"choices": [{"message": {"content": "Un chat."}}]})
        response.headers = {"x-ratelimit-remaining-tokens-minute": "555"}
        return response

    monkeypatch.setattr(backends.requests, "post", fake_post)
    monkeypatch.setenv("MISTRAL_API_KEY", "k")
    quota = {}
    result = backends.chat_mistral_vision(
        config.DEFAULT_CONFIG, "mistral-small-latest", "Décris.", ["QUJD"],
        quota_out=quota,
    )
    assert result == "Un chat."
    assert quota == {"tokens-minute": 555}


def test_chat_dispatcher_passes_quota_to_mistral_only():
    """S3 : le dispatcher chat() transmet quota_out au backend cloud ;
    le quota ne concerne que l'API Mistral."""
    import inspect

    source = inspect.getsource(backends.chat)
    assert "quota_out=quota_out" in source, "le dispatcher transmet le quota"
    assert "chat_ollama" in source
    chat_ollama_source = inspect.getsource(backends.chat_ollama)
    assert "quota_out" not in chat_ollama_source, (
        "le quota n'existe pas côté Ollama (local, pas de limite)"
    )
