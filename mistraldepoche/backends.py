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
) -> str:
    """Discussion avec l'API Mistral (compatible OpenAI, streaming SSE)."""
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


def chat_ollama(
    config: dict,
    model: str,
    messages: list,
    temperature: Optional[float] = None,
    on_chunk: Optional[Callable[[str], None]] = None,
    timeout: Timeout = 300.0,
) -> str:
    """Discussion avec Ollama en local (API /api/chat, streaming NDJSON)."""
    base_url = config.get("ollama_base_url", "http://localhost:11434").rstrip("/")
    payload = {"model": model, "messages": messages, "stream": True}
    if temperature is not None:
        payload["options"] = {"temperature": temperature}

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
) -> str:
    if backend == "mistral":
        return chat_mistral(config, model, messages, temperature, on_chunk)
    if backend == "ollama":
        return chat_ollama(config, model, messages, temperature, on_chunk)
    raise BackendError(f"Backend inconnu : {backend!r}")
