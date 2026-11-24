import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    import tkinter  # noqa: F401
except ImportError:
    pytest.skip("tkinter indisponible (partie GUI non testable ici)", allow_module_level=True)

import poc
from poc import MODEL_CLOUD, SYSTEM_PROMPT, build_messages, poc_model


def test_build_messages_without_selection():
    messages = build_messages("", [], "Salut")
    assert messages == [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "Salut"},
    ]


def test_build_messages_with_selection_and_history():
    history = [
        {"role": "user", "content": "Q1"},
        {"role": "assistant", "content": "R1"},
    ]
    messages = build_messages("mon texte sélectionné", history, "Q2")
    assert [m["role"] for m in messages] == ["system", "system", "user", "assistant", "user"]
    assert "mon texte sélectionné" in messages[1]["content"]
    assert messages[-1] == {"role": "user", "content": "Q2"}


def test_poc_model_cloud_and_local():
    config = {"ollama_model_default": "mistral:7b"}
    assert poc_model(config, "mistral") == MODEL_CLOUD
    assert poc_model(config, "ollama") == "mistral:7b"


def test_install_menu_refused_off_windows(monkeypatch):
    monkeypatch.setattr(poc, "IS_WINDOWS", False)
    assert poc.install_context_menu() == 1


def test_expected_menu_command_not_frozen():
    command = poc.expected_menu_command()
    assert command.startswith('"') and "poc.py" in command


def test_backend_hint_ollama_unreachable(monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    assert "MISTRAL_API_KEY" in poc.backend_hint("ollama", {}, reachable=False)
    assert poc.backend_hint("ollama", {}, reachable=True) == ""


def test_backend_hint_mistral_key(monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    assert "MISTRAL_API_KEY" in poc.backend_hint("mistral", {}, reachable=False)
    monkeypatch.setenv("MISTRAL_API_KEY", "k")
    assert poc.backend_hint("mistral", {}, reachable=False) == ""


def test_apply_api_key(monkeypatch):
    import os

    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    cfg = {"backend": "auto", "mistral_api_key_env": "MISTRAL_API_KEY"}
    assert poc.apply_api_key(cfg, "") == "ollama"
    assert poc.apply_api_key(cfg, "sk-test") == "mistral"
    assert os.environ["MISTRAL_API_KEY"] == "sk-test"


def test_start_global_hotkey_off_windows(monkeypatch):
    monkeypatch.setattr(poc, "IS_WINDOWS", False)
    assert poc.start_global_hotkey(None) is None


def test_error_logging_installs_hooks():
    import sys
    import threading

    old_exc, old_thread = sys.excepthook, threading.excepthook
    try:
        poc._install_error_logging()
        assert sys.excepthook is poc.log_exception
        assert callable(threading.excepthook)
    finally:
        sys.excepthook = old_exc
        threading.excepthook = old_thread


def test_error_log_path_name():
    assert poc._error_log_path().name == "MistralDePoche-POC.error.log"


def test_log_exception_writes_file(tmp_path, monkeypatch):
    monkeypatch.setattr(poc, "_error_log_path", lambda: tmp_path / "err.log")
    poc.log_exception(ValueError, ValueError("boom"), None)
    content = (tmp_path / "err.log").read_text(encoding="utf-8")
    assert "ValueError: boom" in content
