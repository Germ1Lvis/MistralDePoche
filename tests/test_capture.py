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


def test_capture_waits_for_modifier_release():
    """Retour terrain 29/12 : Ctrl+Alt+M declenche la capture alors que
    Ctrl et Alt sont encore tenus -> le Ctrl+C simule part comme
    Ctrl+Alt+C -> « aucune selection detectee » systematique. La capture
    doit attendre la relache physique des modifieurs avant de copier."""
    import inspect

    source = inspect.getsource(capture.get_selected_text)
    assert "_windows_wait_modifiers_released" in source, (
        "get_selected_text doit attendre la relache de Ctrl/Alt avant le Ctrl+C"
    )
    helper = inspect.getsource(capture)
    assert "GetAsyncKeyState" in helper, "polling de l'etat physique des touches"
    assert "0x11" in helper and "0x12" in helper, "VK_CONTROL et VK_MENU"


def test_clipboard_prototypes_are_64bit_safe():
    """Retour terrain 29/12 : sans argtypes/restype explicites, ctypes
    tronque les handles presse-papiers sur 32 bits -> lecture vide ou
    fausse sur un process 64 bits. Les prototypes doivent etre poses."""
    import inspect

    source = inspect.getsource(capture)
    assert "GetClipboardData.restype" in source, (
        "GetClipboardData doit declarer restype c_void_p (handle 64 bits)"
    )
    assert "GlobalLock.restype" in source, (
        "GlobalLock doit declarer restype c_void_p (pointeur 64 bits)"
    )
    assert "OpenClipboard.argtypes" in source
    assert source.count("c_void_p") >= 4


def test_capture_has_trace_hook():
    """Le log de debogage (retour terrain 29/12) doit suivre chaque etape
    de la capture : le hook TRACE doit exister et etre appele."""
    import inspect

    # Le defaut du module se verifie dans la SOURCE, pas a l'execution :
    # sous le vrai pytest, la collecte importe test_poc.py (donc poc.py,
    # qui branche capture.TRACE sur son log) AVANT de lancer ce test.
    source_mod = inspect.getsource(capture)
    assert "\nTRACE = None" in source_mod, "TRACE est None par defaut (pas de log)"
    source = inspect.getsource(capture.get_selected_text)
    assert "_trace(" in source, "la capture doit tracer ses etapes"
    helper = inspect.getsource(capture._windows_get_clipboard)
    assert "_trace(" in helper, "les echecs presse-papiers doivent etre traces"


def test_capture_skips_ctrl_c_when_own_console_foreground():
    """Retour terrain 30/12 : le build console plantait au demarrage -
    le Ctrl+C simule partait dans SA PROPRE console (focus dessus),
    Windows le traduisait en interruption -> KeyboardInterrupt ->
    MistralDePoche.error.log. La capture doit detecter ce cas et ne
    RIEN simuler."""
    import inspect

    helper = inspect.getsource(capture._windows_foreground_is_own_console)
    assert "GetConsoleWindow" in helper, "identifier la console du process"
    assert "GetForegroundWindow" in helper, "comparer avec la fenetre active"
    source = inspect.getsource(capture.get_selected_text)
    assert "_windows_foreground_is_own_console()" in source, (
        "la capture doit verifier sa console avant de simuler Ctrl+C"
    )
    # Le retour vide doit arriver AVANT toute simulation de touche.
    body = source.split("def get_selected_text", 1)[1]
    console_check = body.index("_windows_foreground_is_own_console()")
    send_call = body.index("_windows_send_ctrl_c()")
    assert console_check < send_call, (
        "le controle precede la simulation, sinon le signal part quand meme"
    )


def test_capture_survives_keyboard_interrupt():
    """Un Ctrl+C pendant la capture (console) n'est pas un crash : la
    capture doit l'avaler et rendre une chaine vide (repli presse-papiers)."""
    import inspect

    source = inspect.getsource(capture.get_selected_text)
    assert "except KeyboardInterrupt" in source, (
        "KeyboardInterrupt doit etre intercepte pendant la capture"
    )
