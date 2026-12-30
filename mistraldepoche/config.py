"""Chargement et sauvegarde de la configuration."""

import json
import os
from pathlib import Path

DEFAULT_CONFIG = {
    "backend": "auto",
    "mistral_api_key_env": "MISTRAL_API_KEY",
    "mistral_base_url": "https://api.mistral.ai/v1",
    "ollama_base_url": "http://localhost:11434",
    "ollama_model_default": "gemma3:1b",
    "ollama_vision_model_default": "moondream",
    "default_agent": "mistral_base",
}

CONFIG_FILENAME = "config.json"
VALID_BACKENDS = {"auto", "mistral", "ollama"}


def project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def config_path() -> Path:
    return project_root() / CONFIG_FILENAME


def load_config() -> dict:
    config = dict(DEFAULT_CONFIG)
    path = config_path()
    if path.is_file():
        with open(path, encoding="utf-8") as f:
            user_values = json.load(f)
        if not isinstance(user_values, dict):
            raise ValueError(f"{path} doit contenir un objet JSON")
        config.update(user_values)
    return config


def save_config(config: dict) -> None:
    merged = load_config()
    merged.update(config)
    with open(config_path(), "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=2, ensure_ascii=False)


def resolve_backend(config: dict) -> str:
    """Détermine le backend effectif selon 'backend' et la clé API disponible."""
    mode = config.get("backend", "auto")
    if mode not in VALID_BACKENDS:
        raise ValueError(f"Backend inconnu : {mode!r} (valides : {sorted(VALID_BACKENDS)})")
    if mode == "auto":
        env_name = config.get("mistral_api_key_env", "MISTRAL_API_KEY")
        return "mistral" if os.environ.get(env_name) else "ollama"
    return mode


def mistral_api_key(config: dict) -> str:
    env_name = config.get("mistral_api_key_env", "MISTRAL_API_KEY")
    return os.environ.get(env_name, "")
