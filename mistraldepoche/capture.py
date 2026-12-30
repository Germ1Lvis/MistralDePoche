"""Capture du texte sélectionné et détection de l'application active (Windows).

Sur Windows : simule Ctrl+C pour récupérer la sélection via le presse-papier
(pywin32/ctypes), puis restaure le presse-papier. Sur les autres OS, utilise
pyperclip si disponible, sinon renvoie une chaîne vide.
"""

import platform

IS_WINDOWS = platform.system() == "Windows"

if IS_WINDOWS:
    import ctypes

    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002

    def _setup_prototypes() -> None:
        """Prototypes 64 bits corrects pour le presse-papiers.

        Sans eux, ctypes tronque les handles et pointeurs (HGLOBAL,
        GlobalLock) sur 32 bits : sur un process 64 bits la lecture du
        presse-papiers renvoie n'importe quoi ou rien (retour terrain
        29/12 : « aucune sélection détectée » même après un Ctrl+C
        manuel, dans toutes les applications).
        """
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        user32.OpenClipboard.argtypes = [ctypes.c_void_p]
        user32.OpenClipboard.restype = ctypes.c_int
        user32.GetClipboardData.argtypes = [ctypes.c_uint]
        user32.GetClipboardData.restype = ctypes.c_void_p
        user32.CloseClipboard.restype = ctypes.c_int
        user32.EmptyClipboard.restype = ctypes.c_int
        user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
        user32.SetClipboardData.restype = ctypes.c_void_p
        kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = ctypes.c_void_p
        kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalFree.argtypes = [ctypes.c_void_p]

    _setup_prototypes()


# Trace de débogage (retour terrain 29/12) : poc.py installe ici un
# callable qui écrit chaque étape de la capture dans un log temporaire.
TRACE = None


def _trace(message: str) -> None:
    if TRACE:
        try:
            TRACE(message)
        except Exception:
            pass


def _copy_shortcut() -> str:
    return "{ctrl}c"


def _windows_get_clipboard() -> str:
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    if not user32.OpenClipboard(None):
        _trace("presse-papiers : OpenClipboard refusé (occupé par une autre fenêtre)")
        return ""
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            _trace("presse-papiers : aucun texte (CF_UNICODETEXT absent : fichiers, image... ?)")
            return ""
        locked = kernel32.GlobalLock(handle)
        if not locked:
            _trace("presse-papiers : GlobalLock refusé")
            return ""
        try:
            return ctypes.c_wchar_p(locked).value or ""
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def _windows_set_clipboard(text: str) -> None:
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    if not user32.OpenClipboard(0):
        return
    try:
        user32.EmptyClipboard()
        data = text.encode("utf-16-le") + b"\x00\x00"
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not handle:
            return
        locked = kernel32.GlobalLock(handle)
        if not locked:
            kernel32.GlobalFree(handle)
            return
        try:
            ctypes.memmove(locked, data, len(data))
        finally:
            kernel32.GlobalUnlock(handle)
        user32.SetClipboardData(CF_UNICODETEXT, handle)
    finally:
        user32.CloseClipboard()


def _windows_wait_modifiers_released(timeout: float = 2.0) -> None:
    """Attend la relâche physique de Ctrl et Alt.

    Indispensable après un raccourci global (Ctrl+Alt+M) : au déclenchement
    l'utilisateur tient encore Ctrl et Alt, et le Ctrl+C simulé partirait
    comme Ctrl+Alt+C, qui ne copie rien dans la plupart des applications
    (retour terrain : « aucune sélection détectée » systématique).
    """
    if not IS_WINDOWS:
        return
    import time

    user32 = ctypes.windll.user32
    deadline = time.time() + timeout
    while time.time() < deadline:
        ctrl = user32.GetAsyncKeyState(0x11) & 0x8000
        alt = user32.GetAsyncKeyState(0x12) & 0x8000
        if not ctrl and not alt:
            break
        time.sleep(0.02)


def _windows_send_ctrl_c() -> None:
    import time

    for vk in (0x11, 0x43):
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
    for vk in (0x43, 0x11):
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
    time.sleep(0.25)


def _pyperclip_paste() -> str:
    try:
        import pyperclip
    except ImportError:
        return ""
    try:
        return pyperclip.paste()
    except Exception:
        return ""


def _windows_foreground_is_own_console() -> bool:
    """Vrai si la fenêtre au premier plan est la console de ce process.

    Retour terrain 30/12 : dans le build console (MistralDePoche-console.exe),
    simuler Ctrl+C pendant que NOTRE console a le focus envoie le signal à
    nous-mêmes : Windows traduit Ctrl+C en interruption, Python lève
    KeyboardInterrupt en pleine capture et l'app plante au démarrage
    (MistralDePoche.error.log). Rien d'utile ne peut être sélectionné
    dans notre propre console : on ne simule rien.
    """
    console = ctypes.windll.kernel32.GetConsoleWindow()
    if not console:
        return False
    return console == ctypes.windll.user32.GetForegroundWindow()


def get_selected_text() -> str:
    """Récupère le texte actuellement sélectionné dans l'application active.

    Windows : copie (Ctrl+C), lit le presse-papier, puis restaure l'ancien
    contenu. Autres OS : best-effort via pyperclip (sans copie simulée).
    """
    if not IS_WINDOWS:
        return _pyperclip_paste()
    if _windows_foreground_is_own_console():
        # Notre propre console a le focus (build console) : simuler Ctrl+C
        # nous enverrait le signal d'interruption à nous-mêmes (retour
        # terrain 30/12). Rien à sélectionner ici : repli presse-papiers.
        _trace("capture : fenêtre active = notre console, pas de Ctrl+C simulé")
        return ""
    _trace("capture : attente relâche Ctrl/Alt")
    try:
        _windows_wait_modifiers_released()
        before = _windows_get_clipboard()
        _trace(f"capture : presse-papiers avant = {len(before)} car.")
        _windows_send_ctrl_c()
        selected = _windows_get_clipboard()
        _trace(f"capture : presse-papiers après Ctrl+C simulé = {len(selected)} car.")
    except KeyboardInterrupt:
        # Un Ctrl+C (console) pendant la capture n'est pas un crash :
        # repli presse-papiers, l'app continue.
        _trace("capture : interrompue par un Ctrl+C, repli presse-papiers")
        return ""
    if before and selected == before:
        _trace("capture : presse-papiers inchangé (rien de nouveau copié)")
        return ""
    if before:
        _windows_set_clipboard(before)
    return selected


def clipboard_text() -> str:
    """Texte actuellement dans le presse-papier, sans simuler de copie."""
    if IS_WINDOWS:
        return _windows_get_clipboard()
    return _pyperclip_paste()


def active_window_process_name() -> str:
    """Nom du processus de la fenêtre foreground (Windows), sinon ''."""
    if not IS_WINDOWS:
        return ""
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buffer = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value


APP_CONTEXTS = {
    "Word": "word",
    "PowerPoint": "powerpoint",
    "Excel": "excel",
    "Chrome": "browser",
    "Edge": "browser",
    "Firefox": "browser",
    "Brave": "browser",
    "CATIA": "catia",
    "Hypermesh": "hypermesh",
    "Outlook": "mail",
}


def detect_app_context(window_title: str = "") -> str:
    """Classe le contexte selon le titre de la fenêtre active."""
    title = (window_title or "").lower()
    for keyword, context in APP_CONTEXTS.items():
        if keyword.lower() in title:
            return context
    return "other"


CONTEXT_PROMPTS = {
    "word": "Voici un texte sélectionné dans Word. Peux-tu l'améliorer, le reformuler de façon claire et professionnelle, sans changer son sens ?",
    "powerpoint": "Voici un texte sélectionné dans PowerPoint. Peux-tu le rendre percutant et concis pour une slide ?",
    "excel": "Voici une sélection issue d'Excel. Peux-tu m'aider à l'interpréter ou à la transformer ?",
    "browser": "Voici un texte sélectionné dans mon navigateur. Peux-tu me l'expliquer et me dire pourquoi c'est pertinent ?",
    "catia": "Voici une sélection issue de CATIA. Peux-tu m'aider sur ce point technique (conception, calcul) ?",
    "hypermesh": "Voici une sélection issue d'Hypermesh. Peux-tu m'aider sur ce point de calcul/simulation ?",
    "mail": "Voici un texte sélectionné dans un e-mail. Peux-tu proposer une reformulation adaptée ?",
    "other": "Voici un texte sélectionné. Peux-tu m'en discuter ?",
}


def context_prompt(context: str) -> str:
    return CONTEXT_PROMPTS.get(context, CONTEXT_PROMPTS["other"])
