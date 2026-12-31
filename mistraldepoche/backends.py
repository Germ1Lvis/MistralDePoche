"""Backends de discussion : API Mistral (cloud) et Ollama (local).

Chaque backend expose une unique fonction `chat(config, model, messages, temperature, on_chunk)`
qui envoie la conversation et appelle `on_chunk(texte)` au fil des tokens.
"""

import json
from collections.abc import Callable
from typing import Optional

import requests

from .config import mistral_api_key

Timeout = Optional[float]


class BackendError(RuntimeError):
    pass


# S5 (ADR-10) : keep_alive Ollama. Le modèle reste chargé en RAM entre
# deux questions (réponse plus rapide au 2e message). -1 = toujours.
KEEP_ALIVE_PAYLOADS = {"5m": "5m", "30m": "30m", "always": -1}

# Retour terrain 31/12 (ADR-18) : le délai de lecture des requêtes
# Ollama était codé à 300 s (5 min). Une question locale avec un
# contexte pdf (préfill de ~1750 tokens sans AUCUN token émis pendant
# tout le prétraitement sur une machine modeste) mourait avec
# « Read timed out (read timeout=300.0) » alors que le modèle allait
# répondre ; les questions courtes passaient. Le délai passe à 30
# minutes : l'utilisateur garde le coupe-circuit ↩️ (S5) pour arrêter
# une génération qui traîne. NB : ce délai HTTP n'a RIEN à voir avec
# le réglage keep_alive (combien de temps Ollama garde le modèle en
# RAM), qui lui est bien appliqué dans le payload.
OLLAMA_TIMEOUT = 1800.0


def ollama_keep_alive(config: dict):
    """Valeur keep_alive à envoyer dans le payload Ollama, ou None si le
    réglage est inconnu (Ollama appliquera alors son propre défaut)."""
    return KEEP_ALIVE_PAYLOADS.get(config.get("keep_alive", "5m"))


def strip_images(messages: list) -> list:
    """Retire le champ 'images' de chaque message (garde-fou cloud).

    Les images ne partent JAMAIS vers l'API Mistral : le cadrage local-first
    impose qu'aucune donnée locale ne quitte le poste sans validation. La
    defense en profondeur : même si un appel mal branché envoyait des images,
    elles sont retirées avant l'envoi.
    """
    return [
        {key: value for key, value in message.items() if key != "images"}
        for message in messages
    ]


def extract_quota(headers) -> dict:
    """S3 (V1.3, décision Germain 31/12) : quota restant de l'API Mistral,
    lu dans les en-têtes x-ratelimit-remaining-* de la réponse.

    L'API n'expose pas d'endpoint dédié au quota : la limite restante
    voyage dans les en-têtes de CHAQUE réponse (streaming compris).
    Le suffixe donne la métrique et sa fenêtre, qui varient selon le plan :
    retour terrain 31/12 = x-ratelimit-remaining-tokens-minute ; d'autres
    plans ajoutent -second, -month... (doc : « Limits can apply per
    second, per minute, or per month »). La lecture est donc GÉNÉRIQUE :
    chaque en-tête x-ratelimit-remaining-<suffixe> lisible devient
    {'<suffixe>': int} ; absents ou illisibles = clés omises."""
    quota = {}
    prefix = "x-ratelimit-remaining-"
    for name, value in headers.items():
        key = name.lower()
        if not key.startswith(prefix):
            continue
        try:
            quota[key[len(prefix):]] = int(value)
        except (TypeError, ValueError):
            continue
    return quota


def _post_stream(url: str, headers: dict, payload: dict, timeout: Timeout = None):
    try:
        response = requests.post(url, headers=headers, json=payload, stream=True, timeout=timeout)
    except requests.RequestException as exc:
        raise BackendError(f"Connexion impossible vers {url} : {exc}") from exc
    if response.status_code != 200:
        raise BackendError(
            f"{url} a répondu {response.status_code} : {response.text[:500]}"
        )
    return response


def chat_mistral(
    config: dict,
    model: str,
    messages: list,
    temperature: Optional[float] = None,
    on_chunk: Optional[Callable[[str], None]] = None,
    timeout: Timeout = 120.0,
    quota_out: Optional[dict] = None,
) -> str:
    """Discussion avec l'API Mistral (compatible OpenAI, streaming SSE).

    S3 (V1.3) : si quota_out est fourni, il reçoit le quota restant lu
    dans les en-têtes x-ratelimit-remaining-* de la réponse (les
    en-têtes arrivent avant le corps en streaming)."""
    api_key = mistral_api_key(config)
    if not api_key:
        raise BackendError(
            "Clé API Mistral absente : définis la variable d'environnement "
            f"{config.get('mistral_api_key_env', 'MISTRAL_API_KEY')}"
        )
    base_url = config.get("mistral_base_url", "https://api.mistral.ai/v1").rstrip("/")
    payload = {"model": model, "messages": strip_images(messages), "stream": True}
    if temperature is not None:
        payload["temperature"] = temperature

    response = _post_stream(
        f"{base_url}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        payload=payload,
        timeout=timeout,
    )
    if quota_out is not None:
        quota_out.update(extract_quota(response.headers))

    full = []
    for line in response.iter_lines(decode_unicode=True):
        if not line or not line.startswith("data: "):
            continue
        data = line[len("data: "):]
        if data.strip() == "":
            break
        try:
            chunk = json.loads(data)
        except json.JSONDecodeError:
            continue
        choices = chunk.get("choices") or []
        if not choices:
            continue
        delta = choices[0].get("delta") or {}
        piece = delta.get("content") or ""
        if piece:
            full.append(piece)
            if on_chunk:
                on_chunk(piece)
    return "".join(full)


def chat_mistral_vision(
    config: dict,
    model: str,
    user_text: str,
    images_b64: list,
    temperature: Optional[float] = None,
    timeout: Timeout = 120.0,
    quota_out: Optional[dict] = None,
) -> str:
    """Analyse d'image via l'API Mistral (S7, décision Germain 31/12).

    L'image ne part en ligne QU'après la validation explicite de
    l'utilisateur, à chaque envoi (poc._send demande avant d'appeler).
    Format Chat Completions multimodal : contenu texte + image_url en
    data URI base64 (les images locales sont des PNG réduits). PAS de
    streaming : la réponse complète est attendue (comme la vision locale),
    elle arrive directement en français, sans relais de traduction.
    """
    api_key = mistral_api_key(config)
    if not api_key:
        raise BackendError(
            "Clé API Mistral absente : définis la variable d'environnement "
            f"{config.get('mistral_api_key_env', 'MISTRAL_API_KEY')}"
        )
    base_url = config.get("mistral_base_url", "https://api.mistral.ai/v1").rstrip("/")
    content = [
        {"type": "text", "text": (user_text or "").strip() or "Décris cette image en détail."}
    ]
    for b64 in images_b64:
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": "data:image/png;base64," + b64},
            }
        )
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": content}],
        "stream": False,
    }
    if temperature is not None:
        payload["temperature"] = temperature
    try:
        response = requests.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise BackendError(f"Connexion impossible vers l'API Mistral : {exc}") from exc
    if response.status_code != 200:
        raise BackendError(
            f"L'API Mistral a répondu {response.status_code} : {response.text[:500]}"
        )
    if quota_out is not None:
        quota_out.update(extract_quota(response.headers))
    try:
        data = response.json()
    except ValueError as exc:
        raise BackendError(f"Réponse illisible de l'API Mistral : {exc}") from exc
    choices = data.get("choices") or []
    if not choices:
        return ""
    return (choices[0].get("message") or {}).get("content") or ""


def chat_ollama(
    config: dict,
    model: str,
    messages: list,
    temperature: Optional[float] = None,
    on_chunk: Optional[Callable[[str], None]] = None,
    timeout: Timeout = OLLAMA_TIMEOUT,
) -> str:
    """Discussion avec Ollama en local (API /api/chat, streaming NDJSON)."""
    base_url = config.get("ollama_base_url", "http://localhost:11434").rstrip("/")
    payload = {"model": model, "messages": messages, "stream": True}
    if temperature is not None:
        payload["options"] = {"temperature": temperature}
    keep_alive = ollama_keep_alive(config)
    if keep_alive is not None:
        payload["keep_alive"] = keep_alive

    response = _post_stream(
        f"{base_url}/api/chat",
        headers={"Content-Type": "application/json"},
        payload=payload,
        timeout=timeout,
    )

    full = []
    for line in response.iter_lines(decode_unicode=True):
        if not line:
            continue
        try:
            chunk = json.loads(line)
        except json.JSONDecodeError:
            continue
        message = chunk.get("message") or {}
        piece = message.get("content") or ""
        if piece:
            full.append(piece)
            if on_chunk:
                on_chunk(piece)
    return "".join(full)


def chat(
    backend: str,
    config: dict,
    model: str,
    messages: list,
    temperature: Optional[float] = None,
    on_chunk: Optional[Callable[[str], None]] = None,
    quota_out: Optional[dict] = None,
) -> str:
    if backend == "mistral":
        return chat_mistral(config, model, messages, temperature, on_chunk, quota_out=quota_out)
    if backend == "ollama":
        return chat_ollama(config, model, messages, temperature, on_chunk)
    raise BackendError(f"Backend inconnu : {backend!r}")
