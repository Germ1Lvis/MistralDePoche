import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mistraldepoche import ollama_setup


def test_build_install_command():
    assert ollama_setup.build_install_command("C:/tmp/OllamaSetup.exe") == [
        "C:/tmp/OllamaSetup.exe",
        "/SILENT",
    ]


def test_not_installed_when_absent(monkeypatch, tmp_path):
    monkeypatch.setattr(ollama_setup.shutil, "which", lambda name: None)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert ollama_setup.ollama_executable() == ""
    assert ollama_setup.is_installed() is False


def test_build_pull_command(monkeypatch):
    monkeypatch.setattr(ollama_setup, "ollama_executable", lambda: "C:/ollama/ollama.exe")
    assert ollama_setup.build_pull_command("mistral:7b") == [
        "C:/ollama/ollama.exe", "pull", "mistral:7b",
    ]
    assert ollama_setup.build_pull_command() == [
        "C:/ollama/ollama.exe", "pull", ollama_setup.MODEL_DEFAULT,
    ]


def test_build_pull_command_raises_without_exe(monkeypatch):
    monkeypatch.setattr(ollama_setup, "ollama_executable", lambda: "")
    with pytest.raises(RuntimeError):
        ollama_setup.build_pull_command()


def test_build_serve_command(monkeypatch):
    monkeypatch.setattr(ollama_setup, "ollama_executable", lambda: "C:/ollama/ollama.exe")
    assert ollama_setup.build_serve_command() == ["C:/ollama/ollama.exe", "serve"]


def test_model_default_is_small():
    """Retour terrain n°5 : le défaut doit tenir sur 8 Go de RAM (Chrome ouvert)."""
    assert ollama_setup.MODEL_DEFAULT == "gemma3:1b"
    assert "0,8" in ollama_setup.model_size_hint(ollama_setup.MODEL_DEFAULT)


def test_model_size_hint():
    assert "4,5" in ollama_setup.model_size_hint("mistral:7b")
    assert ollama_setup.model_size_hint("inconnu:99b") != ""


def test_build_rm_command(monkeypatch):
    """S4 (ADR-9) : suppression d'un modèle via ollama rm."""
    monkeypatch.setattr(ollama_setup, "ollama_executable", lambda: "C:/ollama/ollama.exe")
    assert ollama_setup.build_rm_command("gemma3:1b") == [
        "C:/ollama/ollama.exe", "rm", "gemma3:1b",
    ]


def test_build_rm_command_raises_without_exe(monkeypatch):
    monkeypatch.setattr(ollama_setup, "ollama_executable", lambda: "")
    with pytest.raises(RuntimeError):
        ollama_setup.build_rm_command("gemma3:1b")


def test_subprocess_text_calls_decode_fault_tolerant():
    """Non-regression freeze 31/12 : les commandes Windows (installateur,
    ollama pull/rm) sortent en code page OEM que cp1252 refuse sur les
    accents -> UnicodeDecodeError dans le thread de lecture. Tout appel
    texte capture doit decoder avec errors='replace'."""
    import inspect

    source = inspect.getsource(ollama_setup)
    assert source.count("text=True") > 0, "les appels subprocess attendus sont la"
    assert source.count("text=True") == source.count('errors="replace"'), (
        "chaque subprocess.run en mode texte doit avoir errors='replace'"
    )
