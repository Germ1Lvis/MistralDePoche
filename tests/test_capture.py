import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mistraldepoche import capture


def test_clipboard_text_uses_pyperclip(monkeypatch):
    monkeypatch.setattr(capture, "IS_WINDOWS", False)
    fake = types.ModuleType("pyperclip")
    fake.paste = lambda: "texte du presse-papier"
    monkeypatch.setitem(sys.modules, "pyperclip", fake)
    assert capture.clipboard_text() == "texte du presse-papier"


def test_clipboard_text_without_pyperclip(monkeypatch):
    monkeypatch.setattr(capture, "IS_WINDOWS", False)
    monkeypatch.setitem(sys.modules, "pyperclip", None)
    assert capture.clipboard_text() == ""


def test_detect_app_context():
    assert capture.detect_app_context("Rapport final - Word") == "word"
    assert capture.detect_app_context("Mozilla Firefox") == "browser"
    assert capture.detect_app_context("quelque chose") == "other"
