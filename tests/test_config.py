import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mistraldepoche import config


def test_default_config_when_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "project_root", lambda: tmp_path)
    assert config.load_config() == config.DEFAULT_CONFIG


def test_load_existing_config(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "project_root", lambda: tmp_path)
    (tmp_path / "config.json").write_text(
        json.dumps({"backend": "ollama", "ollama_model_default": "mixtral:8x7b"}),
        encoding="utf-8",
    )
    cfg = config.load_config()
    assert cfg["backend"] == "ollama"
    assert cfg["ollama_model_default"] == "mixtral:8x7b"
    assert cfg["mistral_base_url"] == config.DEFAULT_CONFIG["mistral_base_url"]


def test_save_config_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "project_root", lambda: tmp_path)
    config.save_config({"backend": "mistral"})
    saved = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    assert saved["backend"] == "mistral"


def test_resolve_backend_auto_with_key(monkeypatch):
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    assert config.resolve_backend({"backend": "auto"}) == "mistral"


def test_resolve_backend_auto_without_key(monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    assert config.resolve_backend({"backend": "auto"}) == "ollama"


def test_resolve_backend_forced():
    assert config.resolve_backend({"backend": "mistral"}) == "mistral"
    assert config.resolve_backend({"backend": "ollama"}) == "ollama"


def test_resolve_backend_invalid():
    try:
        config.resolve_backend({"backend": "nonsense"})
    except ValueError as exc:
        assert "Backend inconnu" in str(exc)
    else:
        raise AssertionError("ValueError attendue")
