import inspect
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
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert messages[0]["content"] == SYSTEM_PROMPT, (
        "le message system reste le prompt seul : le contexte ne doit plus "
        "y être fusionné (retour terrain 31/12, le petit modèle l'ignore "
        "dès qu'il y a de l'historique)"
    )
    assert "mon texte sélectionné" in messages[-1]["content"], (
        "le contexte voyage dans le DERNIER message user"
    )
    assert messages[-1]["content"].startswith("Q2"), (
        "la question de l'utilisateur reste en tête du message"
    )


def test_build_messages_single_system_message():
    """Regression (retour terrain n°7) : un 2e message system est ignore par
    l'API Mistral, le contexte (fichier joint) etait perdu. Le contexte
    voyage maintenant dans le dernier message user (retour terrain 31/12),
    mais la regle « un seul message system » reste vraie."""
    history = [
        {"role": "user", "content": "Q1"},
        {"role": "assistant", "content": "R1"},
    ]
    messages = build_messages("CONTENU DU FICHIER JOINT", history, "Q2")
    assert [m["role"] for m in messages].count("system") == 1, (
        "un seul message system doit etre envoye"
    )
    assert "CONTENU DU FICHIER JOINT" in messages[-1]["content"], (
        "le modele doit voir le contenu du fichier joint"
    )


def test_build_messages_context_rides_last_user_message():
    """Retour terrain 31/12 (pdf « invisible » en cloud, reproduit au
    1er demarrage puis OK au 2e) : mistral-small-latest IGNORE le contexte
    long fusionne dans le message system des que l'historique n'est pas
    vide. Preuve par test API direct : refus « je ne peux pas analyser un
    fichier sans son contenu » avec 6271 car. dans le system et de
    l'historique ; meme contexte place dans le dernier message user :
    le modele discute le contenu, meme apres un refus antérieur dans
    l'historique. Le contexte voyage donc dans le dernier message user."""
    history = [
        {"role": "user", "content": "Voici le contenu de ce fichier. Peux-tu m'en discuter ?"},
        {"role": "assistant", "content": "Je ne peux pas analyser un fichier sans son contenu."},
    ]
    messages = build_messages("CONTENU DU FICHIER JOINT", history, "Et maintenant ?")
    assert "CONTENU DU FICHIER JOINT" in messages[-1]["content"], (
        "le contexte doit être dans le DERNIER message user"
    )
    assert "CONTENU DU FICHIER JOINT" not in messages[0]["content"], (
        "le contexte ne doit plus être enterré dans le system : le petit "
        "modèle l'ignore dès qu'il y a de l'historique"
    )
    assert messages[-1]["content"].startswith("Et maintenant ?"), (
        "la question de l'utilisateur reste en tête du message"
    )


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
    assert poc._error_log_path().name == "MistralDePoche.error.log"


def test_log_exception_writes_file(tmp_path, monkeypatch):
    monkeypatch.setattr(poc, "_error_log_path", lambda: tmp_path / "err.log")
    poc.log_exception(ValueError, ValueError("boom"), None)
    content = (tmp_path / "err.log").read_text(encoding="utf-8")
    assert "ValueError: boom" in content


def test_compute_window_size_fits_content():
    width, height, x, y = poc.compute_window_size(540, 700, 1920, 1080)
    assert width == 620
    assert height == 720
    assert x == 650
    assert y == 120


def test_compute_window_size_limited_by_screen():
    width, height, x, y = poc.compute_window_size(900, 1200, 800, 600)
    assert width <= 720
    assert height <= 480
    assert x >= 0 and y >= 0


def test_compute_window_size_minimums():
    width, height, _, _ = poc.compute_window_size(100, 100, 1920, 1080)
    assert width == poc.MIN_WIDTH
    assert height == poc.MIN_HEIGHT


def test_build_setx_command():
    assert poc.build_setx_command("MISTRAL_API_KEY", "sk-1") == [
        "setx", "MISTRAL_API_KEY", "sk-1",
    ]


def test_save_api_key_persistent_off_windows(monkeypatch):
    monkeypatch.setattr(poc, "IS_WINDOWS", False)
    assert poc.save_api_key_persistent("MISTRAL_API_KEY", "sk-1") is False


def test_error_callbacks_do_not_capture_exc():
    """
    Regression (retour terrain n°2) : Python supprime la variable d'exception
    a la fin du bloc except. Un callback Tk differe (lambda) ne doit donc jamais
    referencer exc directement, sinon NameError :
    "cannot access free variable 'exc' where it is not associated with a value".
    """
    import re

    src = Path(poc.__file__).read_text(encoding="utf-8")
    handlers = re.findall(r"except [\w.]+ as exc:\n((?:[ \t]+.*\n)+)", src)
    assert handlers, "aucun handler except ... as exc trouve dans poc.py"
    faulty = [
        line.strip()
        for body in handlers
        for line in body.splitlines()
        if "lambda" in line and "{exc}" in line
    ]
    assert not faulty, f"lambda capturant exc (NameError diffee) : {faulty}"


def test_is_model_missing_error():
    assert poc.is_model_missing_error(
        'http://localhost:11434/api/chat a répondu 404 : {"error":"model \'mistral:7b\' not found"}',
        "ollama",
    )
    assert not poc.is_model_missing_error("connexion impossible", "ollama")
    assert not poc.is_model_missing_error("model not found", "mistral")


def test_ask_pull_model_dialog_signature():
    """
    Regression (retour terrain n°4) : _ask_pull_model doit appeler
    _ask_yesno avec le seul message, sinon TypeError au moment de proposer
    le telechargement du modele.
    """
    class FakeApp:
        config = {}

        def _ask_yesno(self, text):
            assert isinstance(text, str)
            return False

        def _append(self, *a, **k):
            pass

        def _refresh_status(self):
            pass

    poc.ChatPoc._ask_pull_model(FakeApp())


def test_offer_ollama_install_dialog_signature():
    """Idem pour _offer_ollama_install (regression retour terrain n°4)."""
    class FakeApp:
        def _ask_yesno(self, text):
            assert isinstance(text, str)
            return False

    poc.ChatPoc._offer_ollama_install(FakeApp())


def test_thinking_indicator_shown_then_cleared():
    """Retour terrain n°5 : l'app affiche « Je réfléchis... » puis le retire."""
    class FakeConv:
        def __init__(self):
            self.ops = []

        def configure(self, *a, **k):
            self.ops.append(("configure", a))

        def mark_set(self, *a):
            self.ops.append(("mark_set", a))

        def mark_gravity(self, *a):
            self.ops.append(("mark_gravity", a))

        def insert(self, *a):
            self.ops.append(("insert", a))

        def delete(self, *a):
            self.ops.append(("delete", a))

        def see(self, *a):
            pass

    conv = FakeConv()

    class FakeApp:
        conversation = conv

    poc.ChatPoc._append_thinking(FakeApp())
    assert any(
        op[0] == "insert" and "Je réfléchis" in str(op[1]) for op in conv.ops
    ), "l'indicateur Je réfléchis... doit etre insere"
    assert any(op[0] == "mark_set" for op in conv.ops), "une marque Tk doit positionner l'indicateur"

    conv.ops.clear()
    poc.ChatPoc._clear_thinking(FakeApp())
    assert any(op[0] == "delete" for op in conv.ops), "l'indicateur doit etre efface au premier mot"


def test_expected_menu_command_frozen():
    old_frozen = getattr(poc.sys, "frozen", False)
    old_executable = poc.sys.executable
    try:
        poc.sys.frozen = True
        poc.sys.executable = "C:/outils/MistralDePoche.exe"
        command = poc.expected_menu_command()
    finally:
        poc.sys.frozen = old_frozen
        poc.sys.executable = old_executable
    assert command.startswith('"C:/outils/MistralDePoche.exe"')
    assert '"%1"' in command, "l'exe doit recevoir le fichier clique-droit via %1"


def test_read_file_text_txt(tmp_path):
    target = tmp_path / "notes.txt"
    target.write_text("Bonjour le fichier", encoding="utf-8")
    text, err = poc.read_file_text(str(target))
    assert err == "" and text == "Bonjour le fichier"


def test_read_file_text_docx(tmp_path):
    import zipfile

    target = tmp_path / "doc.docx"
    xml = (
        "<w:document><w:body>"
        "<w:p>Premier &amp; paragraphe</w:p>"
        "<w:p>Second</w:p>"
        "</w:body></w:document>"
    )
    with zipfile.ZipFile(target, "w") as archive:
        archive.writestr("word/document.xml", xml)
    text, err = poc.read_file_text(str(target))
    assert err == ""
    assert "Premier & paragraphe" in text, "les entites XML doivent etre decodees"
    assert "Second" in text, "les paragraphes doivent etre separes"


def test_read_file_text_unsupported(tmp_path):
    target = tmp_path / "image.png"
    target.write_bytes(b"\x89PNG fake")
    text, err = poc.read_file_text(str(target))
    assert text == "" and "png" in err


def test_read_file_text_missing():
    text, err = poc.read_file_text("Z:/inconnu/absent.txt")
    assert text == "" and "introuvable" in err


def test_read_file_text_truncated(tmp_path):
    target = tmp_path / "long.txt"
    target.write_text("a" * 500, encoding="utf-8")
    text, err = poc.read_file_text(str(target), max_chars=50)
    assert err == ""
    assert text.endswith("(fichier tronqué)")
    assert len(text) < 100


def test_hotkey_hook_avoids_wintypes_ulong_ptr():
    """Regression (retour terrain n°7) : wintypes.ULONG_PTR n'existe pas en
    Python 3.12, le hook plantait au demarrage. Le module doit definir son
    ULONG_PTR via ctypes.c_size_t."""
    import inspect

    source = inspect.getsource(poc.start_global_hotkey)
    assert "wintypes.ULONG_PTR" not in source, (
        "wintypes.ULONG_PTR n'existe pas et fait planter le hook"
    )
    assert "ULONG_PTR = ctypes.c_size_t" in source, (
        "ULONG_PTR doit etre defini via ctypes.c_size_t"
    )


def test_new_conversation_clears_everything():
    appended = []

    class FakeConv:
        def __init__(self):
            self.deleted = []

        def delete(self, start, end):
            self.deleted.append((start, end))

        def configure(self, **kwargs):
            pass

    class FakeFrame:
        def __init__(self):
            self.unpacked = False

        def pack_forget(self):
            self.unpacked = True

    class FakeEntry:
        def __init__(self):
            self.focused = False

        def focus_set(self):
            self.focused = True

    class FakeLabel:
        def __init__(self):
            self.texts = []

        def configure(self, **kwargs):
            if "text" in kwargs:
                self.texts.append(kwargs["text"])

    class FakeApp:
        def __init__(self):
            self.history = [
                {"role": "user", "content": "Q1"},
                {"role": "assistant", "content": "R1"},
            ]
            self.selected_text = "du texte joint"
            self.attached_images = [{"name": "x.png", "b64": "abc"}]
            self.conversation = FakeConv()
            self.ctx_frame = FakeFrame()
            self.entry = FakeEntry()
            self.images_label = FakeLabel()
            self.inline_cancelled = False
            self.transparency_refreshed = 0
            # S4 (ADR-25) : table de pseudonymes vivante, pour vérifier
            # qu'elle meurt bien avec la conversation.
            self._pseudo_table = {
                "Alpha": {"pseudo": "PERS_3F7A", "type": "PERSONNE"},
            }

        def _refresh_images_label(self):
            self.images_label.configure(text=f"{len(self.attached_images)} image(s)")

        def _refresh_transparency(self):
            # S5 (ADR-27) : la ligne permanente doit suivre le nettoyage.
            self.transparency_refreshed += 1

        def _append(self, text, tag=None):
            appended.append((text, tag))

        def _cancel_inline_validation(self):
            self.inline_cancelled = True

    app = FakeApp()
    poc.ChatPoc._new_conversation(app)
    assert app.history == [], "l'historique doit etre vide"
    assert app.selected_text == "", "le contexte doit etre efface"
    assert app.attached_images == [], "les images jointes doivent etre effacees"
    assert app.images_label.texts[-1] == "0 image(s)", "le compteur d'images doit retomber a zero"
    assert app.ctx_frame.unpacked, "le cadre de contexte doit etre masque"
    assert ("1.0", "end") in app.conversation.deleted, "l'affichage doit etre vide"
    assert app.entry.focused, "le curseur doit revenir a la saisie"
    assert any(tag == "meta" for _, tag in appended), "un message meta doit confirmer le flush"
    assert app.inline_cancelled, (
        "un bloc de validation inline en attente doit etre annule par le nettoyage"
    )
    assert app._pseudo_table == {}, (
        "S4 : la table de pseudonymes doit mourir avec la conversation"
    )
    assert app.transparency_refreshed >= 1, (
        "S5 : la ligne de transparence doit se rafraîchir après le nettoyage"
    )


def test_forget_last_removes_last_exchange():
    appended = []

    class FakeApp:
        def __init__(self):
            self.history = [
                {"role": "user", "content": "Q1"},
                {"role": "assistant", "content": "R1"},
                {"role": "user", "content": "Q2"},
                {"role": "assistant", "content": "R2"},
            ]
            self.transparency_refreshed = 0

        def _append(self, text, tag=None):
            appended.append(text)

        def _refresh_transparency(self):
            # S5 (ADR-27) : l'historique envoyé a diminué, la ligne suit.
            self.transparency_refreshed += 1

    app = FakeApp()
    poc.ChatPoc._forget_last(app)
    assert [m["content"] for m in app.history] == ["Q1", "R1"], (
        "la derniere question et sa reponse doivent disparaitre de la memoire du modele"
    )
    assert any("retiré" in t for t in appended), "un message meta doit expliquer le retrait"
    assert app.transparency_refreshed >= 1, (
        "S5 : la ligne de transparence doit se rafraîchir après le retrait"
    )


def test_forget_last_on_empty_history():
    appended = []

    class FakeApp:
        def __init__(self):
            self.history = []

        def _append(self, text, tag=None):
            appended.append(text)

    app = FakeApp()
    poc.ChatPoc._forget_last(app)
    assert app.history == []
    assert any("rien à retirer" in t for t in appended)


def _pdf_bytes(text: str) -> bytes:
    """Construit un pdf minimal valide (avec table xref) contenant du texte."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>"
        ),
    ]
    stream = b"BT /F1 12 Tf 72 720 Td (" + text.encode("utf-8") + b") Tj ET"
    objects.append(
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"
    )
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += str(index).encode() + b" 0 obj\n" + body + b"\nendobj\n"
    xref_pos = len(out)
    out += b"xref\n0 " + str(len(objects) + 1).encode() + b"\n"
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += ("%010d 00000 n \n" % off).encode()
    out += (
        b"trailer\n<< /Size " + str(len(objects) + 1).encode()
        + b" /Root 1 0 R >>\nstartxref\n" + str(xref_pos).encode() + b"\n%%EOF"
    )
    return bytes(out)


def test_read_file_text_pdf(tmp_path):
    target = tmp_path / "cahier.pdf"
    target.write_bytes(_pdf_bytes("Premier paragraphe du pdf de test"))
    text, err = poc.read_file_text(str(target))
    assert err == "", "le pdf doit etre lu : " + err
    assert "Premier paragraphe du pdf de test" in text, (
        "le texte du pdf doit etre extrait (vrai pypdf en CI, stub en local)"
    )


def test_read_file_text_pdf_supported_suffix():
    text, err = poc.read_file_text("Z:/inconnu/absent.pdf")
    assert text == ""
    assert "introuvable" in err, "un pdf absent doit donner l'erreur introuvable, pas type non lu"


def test_read_image_b64_png(tmp_path):
    from PIL import Image

    target = tmp_path / "rouge.png"
    Image.new("RGB", (50, 50), (200, 30, 30)).save(target)
    b64, err = poc.read_image_b64(str(target))
    assert err == "" and len(b64) > 100
    import base64
    import io

    decoded = base64.b64decode(b64)
    assert decoded[:4] == b"\x89PNG", "le resultat doit etre un png encode en base64"
    assert Image.open(io.BytesIO(decoded)).size == (50, 50)


def test_read_image_b64_resized(tmp_path):
    from PIL import Image

    target = tmp_path / "grande.png"
    Image.new("RGB", (3000, 3000), (0, 0, 200)).save(target)
    b64, err = poc.read_image_b64(str(target), max_side=1024)
    assert err == ""
    import base64
    import io

    decoded = base64.b64decode(b64)
    width, height = Image.open(io.BytesIO(decoded)).size
    assert width <= 1024 and height <= 1024, (
        "une image trop grande doit etre reduite avant l'envoi (RAM locale)"
    )


def test_read_image_b64_rejects_text(tmp_path):
    target = tmp_path / "notes.txt"
    target.write_text("Bonjour", encoding="utf-8")
    b64, err = poc.read_image_b64(str(target))
    assert b64 == "" and "type d'image" in err


def test_clipboard_image_off_windows():
    if poc.IS_WINDOWS:
        return
    b64, err = poc.clipboard_image_b64()
    assert b64 == ""
    assert "Windows" in err, "hors Windows le presse-papiers image doit refuser proprement"


def test_build_messages_with_images():
    messages = poc.build_messages("", [], "Que vois-tu ?", images=["abc123"])
    assert messages[-1]["images"] == ["abc123"], (
        "les images doivent etre attachees au dernier message user"
    )
    messages = poc.build_messages("", [], "Que vois-tu ?")
    assert "images" not in messages[-1], "sans image jointe, pas de champ images"


def test_poc_vision_model_default():
    assert poc.poc_vision_model({}) == "moondream"
    config = {"ollama_vision_model_default": "llava:7b"}
    assert poc.poc_vision_model(config) == "llava:7b"


def test_system_prompt_translation_rule():
    """Retour terrain : les demandes de traduction fr-en et en-fr doivent
    pouvoir repondre dans la langue cible, pas forcement en francais."""
    assert "traduction" in poc.SYSTEM_PROMPT, (
        "le prompt system doit exempter les traductions de la regle francais"
    )


def test_build_vision_messages_compact_no_history():
    """Une demande vision n'envoie PAS d'historique (contexte 2K de
    moondream) ; sans image jointe, pas de champ images."""
    messages = poc.build_vision_messages("Que vois-tu ?", ["abc123"])
    assert [m["role"] for m in messages] == ["system", "user"]
    assert messages[-1]["images"] == ["abc123"]
    assert "Que vois-tu ?" in messages[-1]["content"]
    messages = poc.build_vision_messages("Describe this image")
    assert "images" not in messages[-1]


def test_hotkey_hook_accepts_syskeydown():
    """Regression (retour terrain lot 1) : avec Alt maintenu, Windows livre
    WM_SYSKEYDOWN au hook bas niveau, pas WM_KEYDOWN. Ctrl+Alt+M n'etait
    donc jamais detecte. Le callback doit accepter les deux."""
    assert poc.WM_SYSKEYDOWN == 0x0104, "WM_SYSKEYDOWN vaut 0x0104"
    source = inspect.getsource(poc.start_global_hotkey)
    assert "wParam in (WM_KEYDOWN, WM_SYSKEYDOWN)" in source, (
        "Alt modifie le message en WM_SYSKEYDOWN : le hook doit tester les deux"
    )
    assert "ctypes.c_ssize_t" in source, (
        "LRESULT fait 64 bits : c_long tronquerait le retour du callback"
    )


def test_empty_reply_notice_variants():
    """Retour terrain lot 1 : quand le modele repond vide, l'interface doit
    le dire au lieu d'afficher seulement « Reponse terminee »."""
    notice_image = poc.empty_reply_notice(True)
    notice_text = poc.empty_reply_notice(False)
    assert "Réponse vide" in notice_image and "Réponse vide" in notice_text
    assert "image" in notice_image
    assert "image" not in notice_text or "n'a rien dit" in notice_text
    assert notice_image.startswith("⚠️")


def test_send_handles_empty_reply():
    """Source-scan : le worker de _send doit brancher empty_reply_notice
    quand la reponse est vide (comportement GUI non testable hors Windows)."""
    source = inspect.getsource(poc.ChatPoc._dispatch_send)
    assert "empty_reply_notice" in source, (
        "une reponse vide doit declencher un message visible a l'utilisateur"
    )
    assert "reply.strip()" in source, (
        "la detection de reponse vide doit ignorer les blancs"
    )


def test_app_name_and_version():
    """Retour terrain : l'app ne s'appelle plus MistralDePoche-POC.
    Le titre de la fenetre doit porter le nom et la version (alignée sur
    la release : le titre était déjà resté bloqué à V1.1 au moment de
    v1.3.1, il doit suivre chaque release, ici v1.4)."""
    assert poc.APP_VERSION == "1.4"
    source = inspect.getsource(poc.ChatPoc._build_ui)
    assert 'f"MistralDePoche V{APP_VERSION}"' in source, (
        "le titre doit afficher MistralDePoche et sa version, sans suffixe POC"
    )
    main_source = inspect.getsource(poc)
    assert "MistralDePoche-POC" not in main_source, (
        "le nom d'epoque POC ne doit plus apparaitre dans poc.py"
    )


def test_hotkey_prefers_registerhotkey_with_fallback():
    """Retour terrain lot 1 : SetWindowsHookExW refuse par Windows
    (antivirus, exe non signe). RegisterHotKey, l'API officielle des
    raccourcis globaux, doit etre tentee en PREMIER ; le hook clavier
    reste en repli ; l'erreur finale doit contenir les deux codes."""
    source = inspect.getsource(poc.start_global_hotkey)
    assert "RegisterHotKey" in source, (
        "RegisterHotKey doit etre la methode principale du raccourci global"
    )
    assert "WM_HOTKEY" in source, (
        "WM_HOTKEY doit etre traite dans la boucle de messages du thread"
    )
    assert "SetWindowsHookExW" in source, (
        "le hook clavier bas niveau reste en repli si RegisterHotKey echoue"
    )
    assert "get_last_error" in source, (
        "les codes d'erreur Windows exacts doivent etre remontes"
    )


def test_hotkey_constants_windows():
    """Verrouille les constantes du raccourci (WM_HOTKEY, modifieurs)."""
    assert poc.WM_HOTKEY == 0x0312
    assert poc.MOD_ALT == 0x0001
    assert poc.MOD_CONTROL == 0x0002


def test_main_routes_image_files_to_read_image_b64():
    """Retour terrain 29/12 : clic droit Explorateur sur une image ->
    « type non lu ». Le chemin fichier (menu contextuel, ligne de
    commande) doit router les images vers read_image_b64 et les
    attacher, pas vers read_file_text."""
    source = inspect.getsource(poc.main)
    assert "IMAGE_SUFFIXES" in source and "read_image_b64" in source, (
        "main() doit router les fichiers image vers read_image_b64"
    )
    assert "_attach_image" in source, (
        "une image passee en argument doit etre attachee a la conversation"
    )


def test_image_suffixes_cover_common_formats():
    """.jfif/.gif/.tiff sont lus par Pillow : le refuser etait un faux
    negatif (retour terrain : « il ne reconnaît plus les formats »)."""
    for suffix in [".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif", ".tif", ".tiff", ".jfif"]:
        assert suffix in poc.IMAGE_SUFFIXES
    assert ".heic" not in poc.IMAGE_SUFFIXES, (
        "HEIC n'est pas lisible par Pillow sans plugin : garder le refus clair"
    )


def test_on_hotkey_empty_message_is_actionnable():
    """« Aucune selection detectee » seul ne dit pas quoi faire : le
    message doit expliquer le geste attendu (retour terrain 29/12)."""
    source = inspect.getsource(poc.ChatPoc.on_hotkey)
    assert "Sélectionne du TEXTE" in source or "pas besoin" in source, (
        "le message doit expliquer : selectionner du texte, l'app copie seule"
    )


def test_build_vision_messages_english_native():
    """Retour terrain 30/12 : moondream force en francais repondait vide
    ou « !!! ». L'anglais est sa langue naturelle : le prompt vision doit
    etre en anglais, la traduction se fait ensuite par le relais local."""
    messages = poc.build_vision_messages("Que vois-tu ?", ["abc123"])
    system = messages[0]["content"]
    assert "English" in system, "le system prompt vision doit exiger l'anglais"
    content = messages[-1]["content"]
    assert "français" not in content, (
        "plus de consigne francaise : elle poussait moondream au vide"
    )
    assert "Que vois-tu ?" in content, "la question utilisateur est conservee"
    assert messages[-1]["images"] == ["abc123"]


def test_build_vision_messages_default_question():
    """Sans question, une consigne anglaise par defaut doit etre posee."""
    messages = poc.build_vision_messages("", ["img"])
    assert messages[-1]["content"] == "Describe this image in detail."


def test_translate_vision_reply_uses_local_backend(monkeypatch):
    """Le relais de traduction doit passer par Ollama (jamais le cloud :
    une description d'image est une donnee locale) et retourner la
    traduction."""
    captured = {}

    def fake_chat_ollama(config=None, model=None, messages=None, **kwargs):
        captured["model"] = model
        captured["messages"] = messages
        return "Un chat noir dort sur un canape."

    monkeypatch.setattr(poc, "chat_ollama", fake_chat_ollama)
    config = {"ollama_model_default": "gemma3:1b"}
    french, error = poc.translate_vision_reply(config, "A black cat sleeps on a couch.")
    assert error == ""
    assert french == "Un chat noir dort sur un canape."
    assert captured["model"] == "gemma3:1b", "traduction par le modele de chat local"
    asked = captured["messages"][-1]["content"]
    assert "A black cat sleeps on a couch." in asked, "le texte a traduire est envoye"
    source = inspect.getsource(poc.translate_vision_reply)
    assert "chat_ollama" in source, "le relais doit appeler le backend local directement"


def test_translate_vision_reply_reports_errors(monkeypatch):
    """Traduction en echec : erreur explicite, jamais de silence."""

    def fake_chat_ollama(**kwargs):
        raise RuntimeError("modele introuvable")

    monkeypatch.setattr(poc, "chat_ollama", fake_chat_ollama)
    french, error = poc.translate_vision_reply({}, "text")
    assert french == ""
    assert "traduction impossible" in error


def test_send_vision_relay_and_no_streaming():
    """Source-scan : la vision ne streame pas (la reponse anglaise n'est
    pas affichee telle quelle) et passe par le relais de traduction."""
    source = inspect.getsource(poc.ChatPoc._dispatch_send)
    assert "translate_vision_reply" in source, (
        "la reponse vision doit etre traduite par le relais local"
    )
    assert "on_chunk=None if (images or pseudo_active) else on_chunk" in source, (
        "pas de streaming pour la vision ni pour la pseudonymisation active : "
        "la traduction finale est affichee, jamais un pseudonyme a l'ecran"
    )


def test_debug_trace_writes_log(tmp_path, monkeypatch):
    """Retour terrain 29/12 : le log de debogage doit ecrire chaque
    action de capture, pour diagnostiquer avec Germain."""
    log = tmp_path / "MistralDePoche.debug.log"
    monkeypatch.setattr(poc, "_debug_log_path", lambda: log)
    poc._debug_trace("essai de trace")
    content = log.read_text(encoding="utf-8")
    assert "essai de trace" in content
    assert poc.capture_mod.TRACE is poc._debug_trace, (
        "la trace de capture doit etre branchee sur le log de l'app"
    )


def test_on_hotkey_traces_attempts():
    """Chaque Ctrl+Alt+M doit etre logge (reussite comme echec), et
    l'echec doit indiquer le chemin du log."""
    source = inspect.getsource(poc.ChatPoc.on_hotkey)
    assert "_debug_trace" in source, "chaque tentative doit etre tracee"
    assert "_debug_log_path()" in source, (
        "le message d'echec doit pointer vers le log de debogage"
    )


def test_on_hotkey_attaches_clipboard_image_when_no_text(monkeypatch):
    """Retour terrain 31/12 (ADR-19) : Ctrl+Alt+M avec une image dans le
    presse-papiers (copiee, capture d'ecran, fichier image copie dans
    l'Explorateur) affichait « aucune selection detectee » : l'image
    n'atteignait JAMAIS le modele vision, seul le modele texte
    repondait (« il n'y arrive pas »). Le raccourci doit joindre
    l'image comme le bouton Coller une image."""
    monkeypatch.setattr(poc, "get_selected_text", lambda: "")
    monkeypatch.setattr(poc, "clipboard_text", lambda: "")
    monkeypatch.setattr(
        poc, "clipboard_image_b64", lambda max_side=1024: ("abc123", "")
    )
    attached = []
    inserted = []
    messages = []

    class FakeEntry:
        def get(self, start, end):
            return "\n"

        def insert(self, index, text):
            inserted.append(text)

    class FakeApp:
        entry = FakeEntry()

        def _attach_image(self, name, b64):
            attached.append((name, b64))

        def _append(self, text, tag=None):
            messages.append(text)

        def deiconify(self):
            pass

        def lift(self):
            pass

        def attributes(self, *args):
            pass

        def focus_force(self):
            pass

    poc.ChatPoc.on_hotkey(FakeApp())
    assert ("presse-papiers", "abc123") in attached, (
        "l'image du presse-papiers doit etre jointe"
    )
    assert inserted and "image" in inserted[0].lower(), (
        "une question par defaut doit etre prete dans l'invite"
    )
    assert not messages, "aucun message d'echec quand une image est jointe"


def test_on_hotkey_text_wins_over_clipboard_image(monkeypatch):
    """Le texte reste LA priorite du raccourci : une image dans le
    presse-papiers ne doit pas perturber la capture de texte."""
    monkeypatch.setattr(poc, "get_selected_text", lambda: "texte sélectionné")
    monkeypatch.setattr(
        poc, "clipboard_image_b64", lambda max_side=1024: ("abc", "")
    )
    attached = []

    class FakeFrame:
        def pack(self, **kwargs):
            pass

    class FakeEntry:
        def get(self, start, end):
            return "question déjà tapée"

        def insert(self, index, text):
            pass

    class FakeApp:
        entry = FakeEntry()
        ctx_frame = FakeFrame()
        selected_text = ""

        def _set_context(self, text):
            pass

        def _attach_image(self, name, b64):
            attached.append((name, b64))

        def _append(self, text, tag=None):
            pass

        def deiconify(self):
            pass

        def lift(self):
            pass

        def attributes(self, *args):
            pass

        def focus_force(self):
            pass

    app = FakeApp()
    poc.ChatPoc.on_hotkey(app)
    assert app.selected_text == "texte sélectionné", "le texte capturé gagne"
    assert attached == [], "pas d'image jointe quand du texte est capturé"


def test_on_hotkey_no_text_no_image_keeps_actionnable_message(monkeypatch):
    """Ni texte ni image : le message expliquant le geste attendu reste
    affiche (et mentionne desormais le repli image)."""
    monkeypatch.setattr(poc, "get_selected_text", lambda: "")
    monkeypatch.setattr(poc, "clipboard_text", lambda: "")
    monkeypatch.setattr(
        poc,
        "clipboard_image_b64",
        lambda max_side=1024: ("", "aucune image dans le presse-papiers"),
    )
    messages = []

    class FakeApp:
        def _append(self, text, tag=None):
            messages.append(text)

    poc.ChatPoc.on_hotkey(FakeApp())
    assert messages and "aucune sélection détectée" in messages[0], (
        "le message actionnable doit rester affiche"
    )
    assert "IMAGE" in messages[0], (
        "le message doit mentionner le repli image du presse-papiers"
    )


def test_hotkey_hook_prototypes_64bit_safe():
    """Revue QA lot 1 : GetModuleHandleW renvoie un HMODULE, vraie
    adresse 64 bits. Sans restype explicite, ctypes le tronque sur 32
    bits (meme classe de bug que le presse-papiers, retour terrain
    29/12). Le repli hook LL doit poser ses prototypes."""
    source = inspect.getsource(poc)
    assert "GetModuleHandleW.restype" in source, (
        "GetModuleHandleW doit declarer restype c_void_p (HMODULE 64 bits)"
    )
    assert "GetModuleHandleW.argtypes" in source
    assert "SetWindowsHookExW.restype" in source, (
        "SetWindowsHookExW doit declarer restype c_void_p (HHOOK)"
    )


def test_log_exception_ignores_keyboard_interrupt(tmp_path, monkeypatch):
    """Retour terrain 30/12 : le build console ecrivait une traceback
    error.log pour un simple Ctrl+C (arret demande par l'utilisateur).
    KeyboardInterrupt = sortie propre, PAS un crash a journaliser."""
    log = tmp_path / "MistralDePoche.error.log"
    monkeypatch.setattr(poc, "_error_log_path", lambda: log)
    poc.log_exception(KeyboardInterrupt, KeyboardInterrupt(), None)
    assert not log.exists(), "un Ctrl+C ne doit pas ecrire d'error.log"


def test_log_exception_writes_real_errors(tmp_path, monkeypatch):
    """Une vraie exception doit toujours finir dans error.log."""
    log = tmp_path / "MistralDePoche.error.log"
    monkeypatch.setattr(poc, "_error_log_path", lambda: log)
    try:
        raise ValueError("boom")
    except ValueError as exc:
        import sys as _sys
        poc.log_exception(type(exc), exc, exc.__traceback__)
    assert log.exists() and "boom" in log.read_text(encoding="utf-8")


# --- V1.2 S2 (ADR-8) : badge LOCAL/CLOUD + bascule explicite ---


class _FakeBackendBtn:
    def __init__(self):
        self.states = []

    def config(self, state=None):
        self.states.append(state)


class _FakeSwitchApp:
    """App minimal pour tester les methodes de bascule sans Tk reel."""

    def __init__(self):
        self.backend = "ollama"
        self.config = {}
        self.appended = []
        self.local_btn = _FakeBackendBtn()
        self.cloud_btn = _FakeBackendBtn()
        self.transparency_refreshed = 0

    def _append(self, text, tag):
        self.appended.append((text, tag))

    def _set_backend_label(self):
        pass

    def _refresh_backend_buttons(self):
        poc.ChatPoc._refresh_backend_buttons(self)

    def _refresh_transparency(self):
        # S5 (ADR-27) : le filtre cloud change avec le backend.
        self.transparency_refreshed += 1


def test_default_backend_is_local():
    """E04 (decision du 30/12) : LOCAL est le backend par defaut au
    lancement ; AUTO reste disponible via config.json."""
    from mistraldepoche import config as config_mod

    assert config_mod.DEFAULT_CONFIG["backend"] == "ollama", (
        "le defaut doit etre LOCAL, pas auto (cloud des qu'une cle existe)"
    )


def test_backend_badge_local_and_cloud():
    """ADR-8 : la ligne meta avant chaque reponse nomme le backend et le
    modele, dans les deux sens."""
    local = poc.backend_badge("ollama", "gemma3:1b")
    assert "🖥️ LOCAL" in local, local
    assert "gemma3:1b" in local
    assert "(Ollama)" in local
    cloud = poc.backend_badge("mistral", "mistral-small-latest")
    assert "☁️ CLOUD" in cloud, cloud
    assert "mistral-small-latest" in cloud
    assert "(API Mistral)" in cloud


def test_send_shows_backend_badge_before_reply():
    """ADR-8 : le badge doit etre insere dans _send AVANT la reponse,
    pour chaque message (source-scan, comme les conventions du lot 1)."""
    source = inspect.getsource(poc.ChatPoc._dispatch_send)
    assert "backend_badge" in source, (
        "chaque requete doit afficher la ligne meta LOCAL/CLOUD"
    )


def test_switch_backend_to_cloud_persists(monkeypatch):
    """ADR-8/E04 : le clic CLOUD persiste 'backend' en config. Le rappel
    en ligne vit dans _send (à chaque requête), plus au basculement."""
    saved = []
    monkeypatch.setattr(poc, "save_config", lambda cfg: saved.append(dict(cfg)))
    monkeypatch.setattr(poc, "mistral_api_key", lambda cfg: "une-cle")
    app = _FakeSwitchApp()
    poc.ChatPoc._switch_backend(app, "mistral")
    assert app.backend == "mistral"
    assert app.config["backend"] == "mistral"
    assert saved == [{"backend": "mistral"}], "le choix doit etre persiste"
    texts = [t for t, _ in app.appended]
    assert not any("partent en ligne" in t for t in texts), (
        "le rappel en ligne est affiche par _send a chaque requete CLOUD,"
        " pas au basculement"
    )
    assert app.transparency_refreshed >= 1, (
        "S5 : la ligne de transparence suit la bascule de backend"
    )


def test_send_shows_online_notice_every_cloud_message():
    """ADR-8 (décision Germain 31/12) : le rappel « vos requêtes partent
    en ligne » s'affiche à CHAQUE requête CLOUD, y compris au démarrage
    direct en CLOUD (source-scan, conventions du lot 1)."""
    source = inspect.getsource(poc.ChatPoc._dispatch_send)
    assert 'backend == "mistral"' in source and "CLOUD_ONLINE_NOTICE" in source, (
        "_send doit afficher le rappel en ligne a chaque envoi CLOUD"
    )


def test_switch_backend_cloud_without_key_ignored(monkeypatch):
    """ADR-8 : CLOUD sans cle API ne fait rien (bouton grise)."""
    saved = []
    monkeypatch.setattr(poc, "save_config", lambda cfg: saved.append(dict(cfg)))
    monkeypatch.setattr(poc, "mistral_api_key", lambda cfg: "")
    app = _FakeSwitchApp()
    poc.ChatPoc._switch_backend(app, "mistral")
    assert app.backend == "ollama"
    assert saved == []
    assert app.appended == []


def test_switch_backend_same_target_ignored(monkeypatch):
    """Bascule vers le backend deja actif : aucun doublon d'affichage."""
    monkeypatch.setattr(poc, "save_config", lambda cfg: None)
    app = _FakeSwitchApp()
    poc.ChatPoc._switch_backend(app, "ollama")
    assert app.appended == []


def test_refresh_backend_buttons_states(monkeypatch):
    """ADR-8 : le backend ACTIF est grise ; CLOUD reste grise sans cle."""
    app = _FakeSwitchApp()

    monkeypatch.setattr(poc, "mistral_api_key", lambda cfg: "une-cle")
    app.backend = "ollama"
    poc.ChatPoc._refresh_backend_buttons(app)
    assert app.local_btn.states[-1] == "disabled", "backend actif LOCAL = grise"
    assert app.cloud_btn.states[-1] == "normal", "cle presente = CLOUD cliquable"

    monkeypatch.setattr(poc, "mistral_api_key", lambda cfg: "")
    poc.ChatPoc._refresh_backend_buttons(app)
    assert app.cloud_btn.states[-1] == "disabled", "sans cle, CLOUD reste grise"

    app.backend = "mistral"
    poc.ChatPoc._refresh_backend_buttons(app)
    assert app.cloud_btn.states[-1] == "disabled", "backend actif CLOUD = grise"
    assert app.local_btn.states[-1] == "normal"


# --- V1.2 S3 (ADR-9) : panneau Modèles, section lecture ---


def test_models_button_opens_panel():
    """ADR-9 : le bouton ⚙️ Modèles doit ouvrir le panneau (source-scan,
    conventions du lot 1)."""
    build_source = inspect.getsource(poc.ChatPoc._build_ui)
    assert "_open_models_panel" in build_source, "le bouton doit cibler le panneau Modèles"


def test_models_panel_reads_tags_and_ram():
    """S3 : le panneau liste les modèles via /api/tags et affiche la RAM
    TOTALE (pas la RAM libre) avec recommandations surchargeables."""
    source = inspect.getsource(poc.ChatPoc._open_models_panel)
    assert "fetch_installed_models" in source, "lecture via GET /api/tags (zéro dépendance)"
    assert "system_info.total_ram_gb" in source, "profil machine par RAM totale"
    assert "recommendations_text" in source, "recommandations 4/8/16 Go affichées"
    assert "Rafraîchir" in source, "la liste doit être rafraîchissable"
    assert "threading.Thread" in source, "l'interrogation ne doit pas geler l'UI"


def test_models_panel_survives_close_during_fetch():
    """QA S3 (réserve majeure) : fermer le panneau pendant le fetch
    (Ollama absent, timeout 2 s) ne doit PAS lever TclError sur des
    widgets détruits -> error.log parasite. Le callback vérifie que le
    panneau existe encore avant d'y toucher."""
    source = inspect.getsource(poc.ChatPoc._open_models_panel)
    assert "winfo_exists" in source, (
        "le callback du fetch doit vérifier panel.winfo_exists() avant de toucher aux widgets"
    )
    assert "RuntimeError" in source, (
        "l'arrêt de l'app pendant le fetch ne doit pas produire d'error.log"
    )


# --- V1.2 S4 (ADR-9) : panneau Modèles, actions + rôles ---


def test_poc_translation_model_dedicated_with_chat_fallback():
    """S4 : le relais vision utilise un modèle de TRADUCTION dédié
    (clé ollama_translation_model_default), avec repli sur le modèle de
    chat si la clé est absente."""
    dedicated = poc.poc_translation_model(
        {"ollama_translation_model_default": "mistral:7b"}
    )
    assert dedicated == "mistral:7b"
    fallback = poc.poc_translation_model({"ollama_model_default": "gemma3:1b"})
    assert fallback == "gemma3:1b", "sans clé dédiée : repli sur le modèle de chat"


def test_default_config_declares_translation_model():
    from mistraldepoche import config as config_mod

    assert config_mod.DEFAULT_CONFIG["ollama_translation_model_default"], (
        "le rôle traduction doit avoir un défaut (merge load_config)"
    )


def test_translate_vision_reply_uses_translation_model(monkeypatch):
    """S4 : le relais de traduction passe par le modèle de TRADUCTION, pas
    forcément le modèle de chat (E11a : sur 16 Go, un modèle plus gros)."""
    captured = {}

    def fake_chat_ollama(config=None, model=None, messages=None, **kwargs):
        captured["model"] = model
        return "Un chat noir dort sur un canape."

    monkeypatch.setattr(poc, "chat_ollama", fake_chat_ollama)
    config = {
        "ollama_model_default": "gemma3:1b",
        "ollama_translation_model_default": "mistral:7b",
    }
    french, error = poc.translate_vision_reply(config, "A black cat sleeps.")
    assert error == "" and french
    assert captured["model"] == "mistral:7b", (
        "le relais doit utiliser le modèle de traduction dédié"
    )


def test_models_panel_actions_with_explicit_validation():
    """S4 (ADR-9) : pull et rm demandent une validation explicite
    (ask_yesno), tournent en thread, reviennent avec la garde QA S3."""
    source = inspect.getsource(poc.ChatPoc._open_models_panel)
    assert "Télécharger" in source and "Supprimer" in source
    assert "_ask_yesno" in source, "pull ET rm exigent une validation explicite"
    assert "ollama_setup.pull_model" in source
    assert "ollama_setup.rm_model" in source
    assert "threading.Thread" in source, "les opérations longues ne gèlent pas l'UI"
    assert "winfo_exists" in source, "garde QA S3 conservée dans les callbacks"


def test_models_panel_roles_persist_in_config():
    """S4 (ADR-9) : radios chat / vision / traduction persistées en config
    via save_config ; le rôle absent de la liste reste visible."""
    source = inspect.getsource(poc.ChatPoc._open_models_panel)
    assert "ollama_model_default" in source
    assert "ollama_vision_model_default" in source
    assert "ollama_translation_model_default" in source
    assert "save_config" in source, "le choix de rôle est persisté (comme S2)"
    assert "rebuild_roles" in source, "les radios suivent la liste installée"


# --- V1.2 S5 (ADR-10) : réglages de réponse ---


def test_effective_system_prompt_custom_and_default():
    """S5 : prompt système éditable, repli sur le défaut si vide."""
    assert poc.effective_system_prompt({"system_prompt_custom": "Tu es un pirate."}) == (
        "Tu es un pirate."
    )
    assert poc.effective_system_prompt({}) == poc.SYSTEM_PROMPT
    assert poc.effective_system_prompt({"system_prompt_custom": "   "}) == poc.SYSTEM_PROMPT


def test_build_messages_uses_custom_system_prompt():
    """S5 : le prompt édité remplace le défaut dans le message system."""
    messages = poc.build_messages("", [], "Salut", system_prompt="Tu es un pirate.")
    assert messages[0]["content"] == "Tu es un pirate."
    default_messages = poc.build_messages("", [], "Salut")
    assert default_messages[0]["content"] == poc.SYSTEM_PROMPT


def test_send_applies_response_settings():
    """S5 : _send doit passer le prompt effectif à build_messages et la
    température configurée à chat (source-scan, conventions du lot 1)."""
    send_source = inspect.getsource(poc.ChatPoc._dispatch_send)
    assert "effective_system_prompt" in send_source, "prompt actif envoyé au modèle"
    assert "temperature" in send_source, "température des réglages appliquée"


def test_default_config_declares_response_settings():
    from mistraldepoche import config as config_mod

    defaults = config_mod.DEFAULT_CONFIG
    assert defaults["system_prompt_custom"] == ""
    assert defaults["temperature"] is None, "None = défaut de l'API"
    assert defaults["keep_alive"] == "5m"


def test_models_panel_settings_section():
    """S5 (ADR-10) : section Réglages dans le panneau : prompt éditable,
    curseur de température (persisté au relâchement), keep_alive Ollama."""
    source = inspect.getsource(poc.ChatPoc._open_models_panel)
    assert "Réglages de réponse" in source
    assert "Enregistrer le prompt" in source and "Prompt par défaut" in source
    assert "tk.Scale" in source, "curseur de température 0-1"
    assert "ButtonRelease-1" in source, "persistance au relâchement, pas à chaque tick"
    assert "keep_alive" in source, "menu keep_alive Ollama"
    assert "save_config" in source, "réglages persistés en config.json"


def test_setx_survives_oem_output():
    """Non-regression freeze 31/12 : setx sort en code page OEM (cp850,
    « SUCCÈS » = byte 0x90) que le decodage texte cp1252 refuse ->
    UnicodeDecodeError dans le thread de lecture du subprocess, app figee.
    Le decodage doit etre tolerant ( errors='replace' )."""
    source = inspect.getsource(poc.save_api_key_persistent)
    assert 'errors="replace"' in source, (
        "save_api_key_persistent doit decoder la sortie setx avec"
        " errors='replace' ( retour terrain 31/12 )"
    )


# --- V1.2 S6 (retour terrain 31/12) : UX du panneau Modèles ---


def test_download_suggestions_catalog():
    """S6 : le catalogue de téléchargement cite les modèles documentés
    dans les recommandations (system_info.RECOMMENDATIONS)."""
    assert "gemma3:1b" in poc.DOWNLOAD_SUGGESTIONS
    assert "moondream" in poc.DOWNLOAD_SUGGESTIONS
    assert "mistral:7b" in poc.DOWNLOAD_SUGGESTIONS
    assert all(isinstance(m, str) and m for m in poc.DOWNLOAD_SUGGESTIONS)


def test_profile_presets_cover_roles_and_profiles():
    """S6 : chaque profil 4/8/16 Go a un préréglage pour les trois rôles."""
    role_keys = (
        "ollama_model_default",
        "ollama_vision_model_default",
        "ollama_translation_model_default",
    )
    for profile in ("4", "8", "16"):
        preset = poc.PROFILE_PRESETS[profile]
        for key in role_keys:
            assert preset.get(key), f"profil {profile} : {key} manquant"


def test_models_panel_ux_s6():
    """S6 : liste installés non éditable, combobox de téléchargement,
    préréglage temporaire, bouton Enregistrer les rôles, menu contextuel
    dans le panneau (source-scan, retour terrain 31/12)."""
    source = inspect.getsource(poc.ChatPoc._open_models_panel)
    assert 'state="disabled"' in source, "liste des installés en lecture seule"
    assert "ttk.Combobox" in source, "téléchargement par liste proposée"
    assert "Préréglage conseillé" in source, "préréglage des rôles par profil"
    assert "Enregistrer les rôles" in source, "rôles persistés par le bouton"
    assert "pending_roles" in source, "choix de rôles temporaires"
    assert "Installer dans le menu contextuel" in source, (
        "menu contextuel dans les paramètres"
    )
    build_source = inspect.getsource(poc.ChatPoc._build_ui)
    assert "Installer dans le menu contextuel" not in build_source, (
        "le bouton quitte la barre principale (retour terrain 31/12)"
    )


def test_models_panel_roles_button_persists_not_radios():
    """S6 : un clic radio STAGE le choix (pending_roles), seul « Enregistrer
    les rôles » appelle save_config. Le préréglage ne sauvegarde pas non
    plus (source-scan)."""
    source = inspect.getsource(poc.ChatPoc._open_models_panel)
    assert "def stage_role" in source, "le clic radio stage le choix"
    assert "def save_roles" in source, "le bouton Enregistrer écrit la config"
    assert "save_config(dict(pending_roles))" in source, (
        "seul Enregistrer les rôles écrit les trois rôles d'un coup"
    )
    stage_source = source.split("def stage_role", 1)[1].split("def ", 1)[0]
    assert "save_config" not in stage_source, (
        "le clic radio ne doit PLUS écrire dans config.json (S6)"
    )
    preset_source = source.split("def apply_preset", 1)[1].split("def ", 1)[0]
    assert "save_config" not in preset_source, (
        "le préréglage conseillé ne sauvegarde pas sans le bouton"
    )


# --- V1.2 S7 (décision Germain 31/12) : vision cloud avec validation explicite ---


def test_send_vision_cloud_asks_validation():
    """S7 repris par S1 : en mode CLOUD, une image jointe ne part en ligne
    QU'après validation ; S1 remplace la popup par un bloc INLINE. La
    vision cloud reste branchée sur chat_mistral_vision (source-scan)."""
    dispatch_source = inspect.getsource(poc.ChatPoc._dispatch_send)
    assert "MODEL_CLOUD" in dispatch_source, "vision cloud = modèle vision de l'API"
    assert "chat_mistral_vision" in dispatch_source, "backend multimodal dédié"
    assert "analyse LOCALE avec" in dispatch_source, "Rester local = analyse locale"


def test_send_vision_translation_relay_only_local():
    """S7 : le relais de traduction local ne s'applique qu'à la vision
    LOCALE (moondream répond en anglais) ; la vision cloud répond déjà
    en français, pas de relais."""
    source = inspect.getsource(poc.ChatPoc._dispatch_send)
    assert (
        'if reply_text and images and backend == "ollama":' in source
    ), "le relais de traduction doit être conditionné au backend local"


def test_empty_reply_notice_cloud_vision_is_generic():
    """QA S7 : réponse vide en vision CLOUD = message générique (le
    message image parle du « modèle vision local », faux en cloud)."""
    source = inspect.getsource(poc.ChatPoc._dispatch_send)
    assert 'empty_reply_notice(bool(images) and backend == "ollama")' in source


def test_cloud_notice_no_longer_claims_local_images():
    """Retour terrain 31/12 : le rappel CLOUD ne doit plus dire que les
    images restent en LOCAL (S7 : elles peuvent partir après validation
    explicite)."""
    assert "restent analysées en LOCAL" not in poc.CLOUD_ONLINE_NOTICE
    assert "partent en ligne" in poc.CLOUD_ONLINE_NOTICE


def test_settings_button_and_panel_renamed():
    """Retour terrain 31/12 : le panneau s'appelle Paramètres (bouton et
    titre) ; il couvre modèles, rôles, réglages et menu contextuel.
    S3.5 (ADR-24) : le Toplevel s'appelle désormais window, le contenu
    vit dans la frame panel embarquée dans le canvas défilant."""
    build_source = inspect.getsource(poc.ChatPoc._build_ui)
    assert "⚙️ Paramètres" in build_source, "bouton renommé Paramètres"
    panel_source = inspect.getsource(poc.ChatPoc._open_models_panel)
    assert 'window.title("Paramètres")' in panel_source, "titre du panneau"


def test_attach_image_message_is_mode_aware():
    """Retour terrain 31/12 (note 1 du merge) : en mode CLOUD, le message
    d'attachement ne doit plus promettre que l'image restera en LOCAL
    ( S7 : elle peut partir en ligne après validation )."""
    source = inspect.getsource(poc.ChatPoc._attach_image)
    assert "jamais envoyée en ligne" in source, "version LOCAL conservée"
    assert "EN LIGNE si vous validez" in source, (
        "en mode CLOUD le message annonce la validation explicite"
    )
    assert 'self.backend != "ollama"' in source, "le message suit le mode actif"


# --- V1.3 S1 (décision Germain 31/12) : validation inline dans la conversation ---


def test_online_elements_summary_lists_each_element():
    """S1 : la fonction pure liste les éléments qui partent en ligne :
    images (par nom) et texte joint (sélection ou fichier, avec sa
    taille). Liste vide = message texte seul, pas de bloc."""
    assert poc.online_elements_summary([], 0) == [], "rien à valider"
    lines = poc.online_elements_summary(["capture.png", "photo.jpg"], 1200)
    assert lines[0] == "🖼️ image(s) jointe(s) : capture.png, photo.jpg"
    assert "1200 caractères" in lines[1]
    assert "sélection ou fichier" in lines[1], (
        "le texte joint est décrit sans distinction sélection/fichier"
    )


def test_send_uses_inline_validation_for_online_elements():
    """S1 : en mode CLOUD, un message AVEC éléments joints (image,
    sélection, fichier) passe par le bloc inline, PAS par une popup :
    _send ne contient plus de ask_yesno."""
    send_source = inspect.getsource(poc.ChatPoc._send)
    assert "online_elements_summary" in send_source, (
        "_send calcule les éléments qui vont partir en ligne"
    )
    assert "_show_inline_validation" in send_source, "bloc inline en cas d'élément"
    assert "_dispatch_send" in send_source, "l'envoi réel est séparé"
    assert "_ask_yesno" not in send_source, (
        "S1 : plus de popup modale pour la validation d'envoi"
    )


def test_inline_block_has_two_buttons_in_the_flow():
    """S1 : le bloc inline vit DANS la conversation (window_create), avec
    les deux boutons Envoyer en ligne / Rester local, et la résolution
    déclenche l'envoi réel."""
    source = inspect.getsource(poc.ChatPoc._show_inline_validation)
    assert "window_create" in source, "boutons intégrés au fil de la conversation"
    assert "Envoyer en ligne" in source and "Rester local" in source
    assert "partir EN LIGNE" in source, "l'alerte dit ce qui part"
    resolve = inspect.getsource(poc.ChatPoc._resolve_inline_validation)
    assert 'self._resolve_inline_validation(user_text, "mistral")' in source, (
        "Envoyer en ligne → résolution cloud"
    )
    assert 'self._resolve_inline_validation(user_text, "ollama")' in source, (
        "Rester local → résolution locale"
    )
    assert "self._dispatch_send(user_text, backend)" in resolve, (
        "la résolution déclenche l'envoi réel avec le backend choisi"
    )


def test_send_plain_text_cloud_has_no_block():
    """S1 : un message texte SANS élément joint part directement en
    CLOUD (rappel habituel, pas de bloc inline). S4 : le bloc n'apparaît
    pas non plus pour un texte seul sans terme protégé détecté
    (candidats vides = pseudonymisation OFF ou aucun terme dans le
    message) : la validation inline reste réservée à ce qui part."""
    send_source = inspect.getsource(poc.ChatPoc._send)
    assert (
        'if self.backend == "mistral" and (elements or pseudo_candidates):'
        in send_source
    ), (
        "le bloc n'apparaît que si des éléments OU des candidats de "
        "pseudonymisation doivent partir en ligne"
    )


def test_cancel_inline_validation_on_new_send():
    """S1 : un nouvel envoi pendant qu'un bloc attend annule l'ancien
    bloc (les widgets sont détruits, l'annulation est notée)."""
    send_source = inspect.getsource(poc.ChatPoc._send)
    assert "_cancel_inline_validation()" in send_source
    cancel = inspect.getsource(poc.ChatPoc._cancel_inline_validation)
    assert "bar.destroy()" in cancel, "le bloc ne reste pas cliquable"


def test_new_conversation_cancels_pending_inline_validation():
    """QA S1 : « Nouvelle conversation » annule un bloc inline en attente
    (sinon le prochain envoi affichait une note d'annulation fantôme
    alors que le nettoyage avait déjà détruit le bloc)."""
    source = inspect.getsource(poc.ChatPoc._new_conversation)
    assert "_cancel_inline_validation()" in source, (
        "le nettoyage doit passer par l'annulation officielle du bloc"
    )


# --- V1.3 S2 (décision Germain 31/12) : bouton Mettre à jour les modèles ---

def test_update_models_confirm_lists_installed_models():
    """S2 : le message de confirmation liste les modèles installés et
    annonce le re-téléchargement ; liste vide = rien à demander."""
    assert poc.update_models_confirm([]) == "", "rien à mettre à jour"
    message = poc.update_models_confirm(["gemma3:1b", "moondream:1.8b"])
    assert "2 modèle(s)" in message, "le compte des modèles est annoncé"
    assert "gemma3:1b" in message and "moondream:1.8b" in message, (
        "chaque modèle installé est listé"
    )
    assert "ollama pull" in message, "la commande de mise à jour est citée"


def test_update_button_repulls_each_installed_model():
    """S2 : le bouton Mettre à jour les modèles re-pull CHAQUE modèle
    installé (ollama pull = mise à jour), après validation explicite."""
    panel_source = inspect.getsource(poc.ChatPoc._open_models_panel)
    assert "🔄 Mettre à jour les modèles" in panel_source, "le bouton existe"
    assert "update_all_models" in panel_source, "l'action est branchée"
    assert 'names = [m["name"] for m in state["models"]]' in panel_source, (
        "la mise à jour porte sur les modèles installés affichés"
    )
    assert "ollama_setup.pull_model(name)" in panel_source, (
        "chaque modèle passe par ollama pull (commande de mise à jour)"
    )


def test_update_worker_guards_panel_and_reports_failures():
    """S2 : le thread de mise à jour vérifie que le panneau existe encore
    à chaque étape (fermeture pendant un pull) et rapporte les échecs."""
    panel_source = inspect.getsource(poc.ChatPoc._open_models_panel)
    assert "def set_status" in panel_source and "winfo_exists" in panel_source, (
        "les callbacks du thread vérifient le panneau"
    )
    assert "failed.append(name)" in panel_source, "les échecs sont collectés"
    assert "Échec de la mise à jour" in panel_source, "les échecs sont affichés"
    assert "refresh_models(final_status=final_status)" in panel_source, (
        "la liste est rafraîchie à la fin ET le bilan survit au refresh "
        "(retour terrain V1.3 : le comptage ne doit pas l'écraser)"
    )


def test_cloud_reply_displays_remaining_quota():
    """S3 : après chaque réponse CLOUD, la conversation affiche la ligne
    « Quota API restant » (requêtes et/ou tokens), lue dans les en-têtes
    x-ratelimit-remaining-* ; jamais en LOCAL."""
    dispatch_source = inspect.getsource(poc.ChatPoc._dispatch_send)
    assert 'if backend == "mistral" and quota:' in dispatch_source, (
        "la ligne n'apparaît qu'en CLOUD, et seulement si l'API a répondu"
    )
    assert "quota_display(quota)" in dispatch_source, (
        "le quota est formaté par la fonction pure quota_display"
    )
    assert "quota_out=quota" in dispatch_source, (
        "les deux chemins cloud (chat et vision) remplissent le quota"
    )


def test_quota_display_formats_windows_and_metrics():
    """S3 (retour terrain 31/12) : extract_quota renvoie des suffixes
    variables selon le plan ('tokens-minute' observé en réel).
    quota_display sépare métrique et fenêtre et formate lisiblement :
    « 499 979 token(s)/min ». Suffixe inconnu = affiché brut, jamais
    d'erreur ; dict vide = ligne vide."""
    assert poc.quota_display({"tokens-minute": 499979}) == (
        "📊 Quota API restant : 499 979 token(s)/min"
    )
    assert poc.quota_display({
        "tokens-second": 12000, "requests-minute": 45,
    }) == "📊 Quota API restant : 12 000 token(s)/s, 45 requête(s)/min"
    assert poc.quota_display({"tokens-month": 1000000}) == (
        "📊 Quota API restant : 1 000 000 token(s)/mois"
    )
    assert poc.quota_display({}) == "", "pas de quota = pas de ligne"
    unknown = poc.quota_display({"ocr-pages-minute": 99})
    assert "99" in unknown and "ocr-pages" in unknown, (
        "suffixe inconnu = affiché brut plutôt que perdu"
    )


def test_app_files_are_hidden_after_writes():
    """S4 : debug.log et error.log deviennent cachés à chaque écriture
    (mémoïsé), config.json au démarrage s'il existait déjà."""
    import inspect

    trace_source = inspect.getsource(poc._debug_trace)
    assert "_ensure_hidden(path)" in trace_source, "debug.log caché à l'écriture"
    log_source = inspect.getsource(poc.log_exception)
    assert "_ensure_hidden(path)" in log_source, "error.log caché à l'écriture"
    ensure_source = inspect.getsource(poc._ensure_hidden)
    assert "_hidden_files" in ensure_source, "mémoïsation : un essai par session"
    assert "set_hidden(path)" in ensure_source, "délègue à config.set_hidden"


def test_startup_hides_preexisting_files():
    """S4 : au démarrage, les fichiers créés par une version antérieure
    (config.json, debug.log) deviennent cachés, SANS en créer de nouveaux."""
    import inspect

    main_source = inspect.getsource(poc.main)
    assert "config_path()" in main_source and "_debug_log_path()" in main_source
    assert "_ensure_hidden(startup_path)" in main_source
    assert "is_file()" in main_source, "aucun fichier n'est créé au démarrage"
    assert "_error_log_path()" not in main_source, (
        "error.log n'est pas créé au démarrage : caché à sa première écriture"
    )


def test_update_all_models_blocks_double_click():
    """QA S2 : un double-clic ne lance pas deux mises à jour parallèles
    (drapeau state['updating'], réarmé à la fin de la mise à jour)."""
    panel_source = inspect.getsource(poc.ChatPoc._open_models_panel)
    assert 'state["updating"]' in panel_source, "le drapeau de mise à jour existe"
    assert '"Mise à jour déjà en cours..."' in panel_source, (
        "un clic pendant la mise à jour est refusé avec un message"
    )
    assert 'state["updating"] = False' in panel_source, "le drapeau est réarmé à la fin"


# --- V1.3 S5 (décision Germain 31/12) : un seul échange à la fois ---

def test_send_refused_while_generating():
    """S5 : un nouvel envoi pendant qu'une réponse se génère est REFUSÉ
    (retour terrain 31/12 : le 2e message partait en parallèle, s'intégrait
    à la réponse en cours et laissait des échanges croisés). Le message
    reste dans la zone d'invite (garde AVANT entry.delete) avec un court
    message d'attente."""
    source = inspect.getsource(poc.ChatPoc._send)
    guard = source.index('if getattr(self, "_busy", False):')
    assert guard < source.index('self.entry.delete("1.0", "end")'), (
        "le refus arrive avant la vidange de la zone d'invite : "
        "le message doit rester prêt à partir"
    )
    assert "pas tout de suite" in source, "court message d'attente affiché"
    assert "zone d'invite" in source, (
        "le message dit explicitement que le texte reste dans l'invite"
    )


def test_inline_validation_click_refused_while_generating():
    """S5 : le clic sur « Envoyer en ligne » pendant une génération est
    refusé SANS détruire le bloc : il reste cliquable au tour suivant."""
    source = inspect.getsource(poc.ChatPoc._resolve_inline_validation)
    guard = source.index('if getattr(self, "_busy", False):')
    assert guard < source.index("self._cancel_inline_validation()"), (
        "le refus arrive avant l'annulation du bloc inline"
    )


def test_dispatch_send_tokens_generations():
    """S5 : _dispatch_send pose _busy et un jeton de génération ; le worker
    dont le jeton ne correspond plus jette sa réponse (interruption ↩️ ou
    🧹). Toutes les actions différées passent par post(), qui vérifie le
    jeton à l'exécution : rien d'une génération interrompue ne s'affiche
    ni n'entre dans l'historique."""
    source = inspect.getsource(poc.ChatPoc._dispatch_send)
    assert "self._busy = True" in source, "la génération marque l'app occupée"
    assert "self._generation += 1" in source, "chaque envoi a son jeton"
    assert source.count("generation != self._generation") >= 3, (
        "le worker vérifie son jeton avant d'afficher quoi que ce soit "
        "(erreur, réponse, après traduction locale)"
    )
    assert "def post(fn):" in source, (
        "les actions différées passent par post(), muettes si interrompues"
    )
    assert "release_busy" in source, "_busy est relâché à la fin normale"


def test_forget_last_interrupts_ongoing_generation():
    """S5 : pendant une réflexion, « ↩️ Retirer le dernier échange » est le
    coupe-circuit choisi par Germain : le jeton est incrémenté (la réponse
    du worker sera jetée), l'indicateur « Je réfléchis... » est retiré et
    l'échange en cours sort de la mémoire du modèle."""
    source = inspect.getsource(poc.ChatPoc._forget_last)
    assert source.index('if getattr(self, "_busy", False):') < source.index(
        "self._generation += 1"
    ), "la branche coupe-circuit existe et agit sur le jeton"
    assert "self._busy = False" in source, "l'app redevient disponible"
    assert "self._clear_thinking()" in source, (
        "l'indicateur de réflexion est retiré immédiatement"
    )
    assert "Réflexion arrêtée" in source, "message explicite d'interruption"


def test_new_conversation_interrupts_ongoing_generation():
    """S5 : 🧹 Nouvelle conversation pendant une génération l'interrompt :
    sans ça, la réponse du worker aurait pollué l'affichage nettoyé et le
    nouvel historique vide."""
    source = inspect.getsource(poc.ChatPoc._new_conversation)
    assert 'if getattr(self, "_busy", False):' in source, (
        "la nouvelle conversation vérifie qu'une génération tourne"
    )
    assert source.index("self._generation += 1") < source.index(
        "self.history.clear()"
    ), "le jeton est invalidé avant le nettoyage de l'historique"


def test_busy_and_generation_initialized():
    """S5 : l'état est posé dans __init__ : getattr(self, '_busy', False)
    ne doit jamais tomber sur un attribut absent."""
    source = inspect.getsource(poc.ChatPoc.__init__)
    assert "self._busy = False" in source, "l'app démarre disponible"
    assert "self._generation = 0" in source, "jeton initialisé"


def test_dispatch_send_traces_context_size():
    """Retour terrain 31/12 (pdf non vu par le modèle) : chaque envoi trace
    la taille du contexte et de l'historique dans le log de débogage :
    le jour où un joint ne part pas, le log dit immédiatement
    « contexte=0 car. »."""
    source = inspect.getsource(poc.ChatPoc._dispatch_send)
    assert "_debug_trace(" in source, "chaque envoi est traçé"
    assert "contexte=" in source and "historique=" in source, (
        "la trace donne les tailles qui discriminent un contexte perdu"
    )


def test_explicit_file_never_falls_back_to_clipboard():
    """Retour terrain 31/12 (pdf « invisible » en cloud) : un fichier donné
    en argument (clic droit Explorateur) qui échoue à la lecture ne doit
    PAS replier silencieusement sur le presse-papiers : l'utilisateur
    croyait discuter son fichier alors que le modèle recevait le contenu
    du presse-papiers. L'erreur doit être affichée DANS l'app (le print
    est invisible dans l'exe fenêtré)."""
    source = inspect.getsource(poc.main)
    assert 'elif args.file:' in source, (
        "un fichier explicite est une branche à part, sans repli"
    )
    assert "get_selected_text() or clipboard_text()" not in source.split(
        'elif args.file:'
    )[1].split("elif args.no_capture")[0], (
        "la branche fichier ne fait aucun repli presse-papiers"
    )
    assert 'app._append(f"\\n⚠️ Fichier non lu : {file_error}\\n\\n", "error")' in source, (
        "l'erreur de lecture est affichée dans la conversation"
    )


# --- Retour terrain 31/12 (2e session) : repli hook mort en 64 bits ---

def test_hook_fallback_sets_explicit_argtypes():
    """Log debug 13:10:48 : « RegisterHotKey (erreur 1409) puis hook :
    argument 3: OverflowError: int too long to convert ». Sans argtypes
    sur SetWindowsHookExW, le hmod 64 bits (argument 3) passait par la
    conversion int 32 bits par défaut : dès que GetModuleHandleW renvoie
    une adresse haute, OverflowError et le repli hook était MORT (2e
    instance sans aucun raccourci, actif=False). Les prototypes doivent
    être posés explicitement (convention du projet)."""
    source = inspect.getsource(poc.start_global_hotkey)
    assert "SetWindowsHookExW.argtypes" in source, (
        "les types d'arguments du hook sont posés explicitement"
    )
    args = source.split("SetWindowsHookExW.argtypes = [")[1].split("]")[0]
    assert "ctypes.c_void_p" in args, (
        "hmod (HMODULE, adresse 64 bits) et lpfn passent en c_void_p : "
        "c'est le débordement de hmod qui tuait le repli"
    )
    assert args.index("c_void_p") < args.rindex("c_uint32"), (
        "dwThreadId reste un DWORD 32 bits en dernier"
    )


# --- ADR-20 (V1.3.1) : garde mono-instance, décision Germain 31/12 ---

def test_main_second_instance_forwards_and_exits(monkeypatch):
    """2e lancement : AUCUNE nouvelle fenêtre ; la demande (fichier du
    clic droit) part dans le relais et l'instance quitte proprement."""
    monkeypatch.setattr(
        poc.single_instance, "acquire_instance_lock",
        lambda: (None, "already-running"),
    )
    forwarded = []

    def fake_forward(file_path):
        forwarded.append(file_path)
        return True, ""

    monkeypatch.setattr(poc.single_instance, "forward_launch", fake_forward)

    class Boom:
        def __init__(self, *a, **k):
            raise AssertionError("2e instance : la fenêtre ne doit jamais être créée")

    monkeypatch.setattr(poc, "ChatPoc", Boom)
    monkeypatch.setattr(sys, "argv", ["MistralDePoche.exe", "C:\\tmp\\rapport.pdf"])
    rc = poc.main()
    assert rc == 0
    assert forwarded == ["C:\\tmp\\rapport.pdf"], (
        "le fichier du clic droit doit etre transmis a la fenêtre existante"
    )


def test_main_first_instance_holds_lock_and_clears_stale_relay(monkeypatch):
    """1er lancement : le verrou est posé, un reste de relais est purgé,
    et le handle vit aussi longtemps que la fenêtre."""
    lock = object()
    monkeypatch.setattr(
        poc.single_instance, "acquire_instance_lock", lambda: (lock, "")
    )
    cleared = []
    monkeypatch.setattr(
        poc.single_instance, "clear_relay", lambda: cleared.append(True)
    )
    locks_seen = []

    class FakeWindow:
        def __init__(self, selected_text="", use_hotkey=True):
            pass

        def _attach_image(self, name, b64):
            pass

        def _append(self, text, tag=None):
            pass

        def mainloop(self):
            locks_seen.append(getattr(self, "_instance_lock", "MANQUANT"))

    monkeypatch.setattr(poc, "ChatPoc", FakeWindow)
    monkeypatch.setattr(sys, "argv", ["MistralDePoche.exe", "--no-capture"])
    rc = poc.main()
    assert rc == 0
    assert cleared == [True], "le relais hérité doit etre purgé à l'ouverture"
    assert locks_seen == [lock], (
        "la fenêtre doit porter le handle du mutex jusqu'à sa fermeture"
    )


def test_poll_relay_forwards_file_to_existing_window(monkeypatch):
    """Le poll consomme la demande : la fenêtre passe DEVANT puis joint
    le fichier demandé (même chemin que le bouton « Joindre »)."""
    calls = []

    class FakeApp:
        _relay_last_error = ""
        _poll_relay = poc.ChatPoc._poll_relay

        def _front_window(self):
            calls.append("front")

        def _attach_file_path(self, path):
            calls.append(("attach", path))

        def _append(self, text, tag=None):
            calls.append(("append", text))

        def after(self, ms, fn):
            calls.append(("after", ms))

    monkeypatch.setattr(
        poc.single_instance, "consume_relay",
        lambda: ({"file": "C:\\tmp\\note.txt"}, ""),
    )
    app = FakeApp()
    poc.ChatPoc._poll_relay(app)
    assert ("attach", "C:\\tmp\\note.txt") in calls, (
        "le fichier relayé doit etre joint a la fenêtre existante"
    )
    assert "front" in calls, "la fenêtre existante doit passer au premier plan"
    assert calls.index("front") < calls.index(("attach", "C:\\tmp\\note.txt")), (
        "la fenêtre se montre avant de charger le fichier"
    )


def test_poll_relay_without_request_reschedules_silently(monkeypatch):
    """Aucune demande : rien d'affiché, le poll se reprogramme."""
    scheduled = []

    class FakeApp:
        _relay_last_error = ""
        _poll_relay = poc.ChatPoc._poll_relay

        def _front_window(self):
            raise AssertionError("rien a mettre devant sans demande")

        def _attach_file_path(self, path):
            raise AssertionError("rien a joindre sans demande")

        def _append(self, text, tag=None):
            raise AssertionError("rien a afficher sans demande")

        def after(self, ms, fn):
            scheduled.append((ms, getattr(fn, "__name__", "?")))

    monkeypatch.setattr(
        poc.single_instance, "consume_relay", lambda: (None, "")
    )
    poc.ChatPoc._poll_relay(FakeApp())
    assert scheduled == [(poc.RELAY_POLL_MS, "_poll_relay")], (
        "le poll doit se reprogrammer a intervalle constant"
    )


def test_poll_relay_error_displayed_once(monkeypatch):
    """Erreur de relais : affichée une seule fois par erreur identique,
    pas un message par poll de 500 ms."""
    messages = []

    class FakeApp:
        _relay_last_error = ""
        _poll_relay = poc.ChatPoc._poll_relay

        def _front_window(self):
            pass

        def _attach_file_path(self, path):
            pass

        def _append(self, text, tag=None):
            messages.append(text)

        def after(self, ms, fn):
            pass

    monkeypatch.setattr(
        poc.single_instance, "consume_relay",
        lambda: (None, "relais non supprimé : verrouillé"),
    )
    app = FakeApp()
    poc.ChatPoc._poll_relay(app)
    poc.ChatPoc._poll_relay(app)
    poc.ChatPoc._poll_relay(app)
    assert len(messages) == 1, (
        "la même erreur de relais ne doit pas etre reaffichee a chaque poll"
    )
    monkeypatch.setattr(
        poc.single_instance, "consume_relay",
        lambda: (None, "relais illisible : autre cause"),
    )
    poc.ChatPoc._poll_relay(app)
    assert len(messages) == 2, "une NOUVELLE erreur doit par contre s'afficher"


def test_poll_relay_scheduled_from_init():
    """La fenêtre qui tient le verrou démarre le poll dès sa création."""
    source = inspect.getsource(poc.ChatPoc.__init__)
    assert "self.after(RELAY_POLL_MS, self._poll_relay)" in source, (
        "le poll du relais doit etre programmé a l'ouverture de la fenêtre"
    )


def test_attach_file_path_replaces_context(tmp_path):
    """Relais = clic droit sur une app ouverte : le fichier REMPLACE le
    contexte courant (décision Germain 31/12), question par défaut prete."""
    doc = tmp_path / "note.txt"
    doc.write_text("CONTENU DU FICHIER RELAYE", encoding="utf-8")
    inserted = []
    packed = []
    contexts = []
    appended = []

    class FakeEntry:
        def get(self, start, end):
            return "\n"

        def insert(self, index, text):
            inserted.append(text)

    class FakeFrame:
        def pack(self, **kwargs):
            packed.append(True)

    class FakeApp:
        entry = FakeEntry()
        ctx_frame = FakeFrame()
        selected_text = "ANCIEN CONTEXTE"

        def _set_context(self, text):
            contexts.append(text)

        def _append(self, text, tag=None):
            appended.append(text)

    app = FakeApp()
    poc.ChatPoc._attach_file_path(app, str(doc))
    assert app.selected_text == "CONTENU DU FICHIER RELAYE", (
        "le fichier relayé remplace le contexte courant"
    )
    assert packed and contexts == ["CONTENU DU FICHIER RELAYE"]
    assert appended and "note.txt" in appended[0] and "25 car." in appended[0], (
        "le message de joint doit nommer le fichier et sa taille"
    )
    assert inserted and "Voici le contenu de ce fichier" in inserted[0]


def test_attach_file_path_image_branch(monkeypatch):
    """Un fichier image relayé prend le chemin image (jamais du texte)."""
    attached = []
    appended = []

    class FakeApp:
        selected_text = "ANCIEN"

        def _attach_image(self, name, b64):
            attached.append((name, b64))

        def _append(self, text, tag=None):
            appended.append(text)

    monkeypatch.setattr(poc, "read_image_b64", lambda path: ("abc123", ""))
    app = FakeApp()
    poc.ChatPoc._attach_file_path(app, "C:/tmp/capture.png")
    assert attached == [("capture.png", "abc123")], (
        "l'image relayée doit etre jointe comme le bouton « Coller une image »"
    )
    assert app.selected_text == "ANCIEN", "une image ne touche pas le contexte texte"
    assert not appended or all("Fichier joint" not in t for t in appended)


def test_attach_file_path_error_keeps_context(monkeypatch):
    """Fichier relayé illisible : l'erreur est affichée dans la
    conversation (jamais de repli silencieux), le contexte est conservé."""
    messages = []

    class FakeApp:
        selected_text = "ANCIEN CONTEXTE"

        def _append(self, text, tag=None):
            messages.append((text, tag))

    monkeypatch.setattr(
        poc, "read_file_text", lambda path, max_chars=60000: ("", "accès refusé")
    )
    app = FakeApp()
    poc.ChatPoc._attach_file_path(app, "C:\\tmp\\verrouillé.txt")
    assert app.selected_text == "ANCIEN CONTEXTE", (
        "un fichier non lu ne doit pas ecraser le contexte courant"
    )
    assert messages and "accès refusé" in messages[0][0], (
        "l'erreur de lecture doit etre affichée dans la conversation"
    )


def test_attach_file_dialog_delegates_to_shared_path():
    """Le bouton « Joindre » et le relais mono-instance partagent le même
    chemin de code (pas deux logiques de joint divergentes)."""
    source = inspect.getsource(poc.ChatPoc._attach_file)
    assert "self._attach_file_path(path)" in source, (
        "le dialogue doit deleguer au chemin partage"
    )
    assert "self._front_window()" in source, (
        "le dialogue remet la fenêtre devant apres le choix"
    )


# --- V1.4 S1 (ADR-21) : mémoire du backend dans l'historique ---

def test_history_entry_records_backend():
    """S1 : un échange mémorisé porte le backend qui l'a traité (fondation
    du filtre S2 : pour filtrer, il faut d'abord se souvenir)."""
    entry = poc.history_entry("user", "ma question", "mistral")
    assert entry == {"role": "user", "content": "ma question", "backend": "mistral"}
    entry2 = poc.history_entry("assistant", "ma réponse", "ollama")
    assert entry2["backend"] == "ollama"


def test_build_messages_never_leaks_history_metadata():
    """ADR-21, piège repéré à l'implémentation : build_messages passait
    l'historique TEL QUEL dans le payload ; la clé locale « backend »
    serait partie vers l'API. Seuls role et content doivent partir."""
    history = [
        poc.history_entry("user", "Q1", "mistral"),
        poc.history_entry("assistant", "R1", "ollama"),
        {"role": "user", "content": "Q2", "backend": "ollama", "piège": "x"},
    ]
    messages = build_messages("", history, "Q3")
    for m in messages:
        assert set(m.keys()) == {"role", "content"}, (
            "aucune métadonnée locale de l'historique ne doit atteindre l'API"
        )
    assert [m["content"] for m in messages[1:-1]] == ["Q1", "R1", "Q2"], (
        "le contenu de l'historique passe intégralement (comportement "
        "inchangé tant que S2 n'est pas livré)"
    )


def test_dispatch_send_records_backend_on_both_sides():
    """La question ET la réponse de chaque échange mémorisent le backend
    qui les a traitées (S1, ADR-21)."""
    source = inspect.getsource(poc.ChatPoc._dispatch_send)
    assert 'history_entry("user", user_text, backend)' in source, (
        "la question mémorisée doit porter son backend"
    )
    assert 'history_entry("assistant", reply_text, backend)' in source, (
        "la réponse mémorisée doit porter son backend"
    )
    assert '{"role": "user", "content": user_text}' not in source, (
        "plus d'entrée d'historique sans backend"
    )


# --- V1.4 S2 (ADR-22) : filtre d'historique réglable ---

def test_cloud_history_mode_default_and_failsafe():
    """S2 : défaut = double mémoire (cloud_only) ; valeur inconnue ->
    cloud_only (fail-safe : une faute de frappe dans config.json ne
    doit jamais provoquer un export silencieux)."""
    assert poc.cloud_history_mode({}) == poc.CLOUD_HISTORY_CLOUD_ONLY
    assert (
        poc.cloud_history_mode({"cloud_history_mode": "full"})
        == poc.CLOUD_HISTORY_FULL
    )
    assert (
        poc.cloud_history_mode({"cloud_history_mode": "tout-part"})
        == poc.CLOUD_HISTORY_CLOUD_ONLY
    )


def test_history_for_backend_double_memoire_cloud_only():
    """Double mémoire : le cloud ne reçoit QUE les échanges faits en
    cloud. L'historique de l'app n'est pas modifié (copie)."""
    history = [
        poc.history_entry("user", "Q1", "mistral"),
        poc.history_entry("assistant", "R1", "mistral"),
        poc.history_entry("user", "Q2", "ollama"),
        poc.history_entry("assistant", "R2", "ollama"),
    ]
    sent = poc.history_for_backend(
        history, "mistral", poc.CLOUD_HISTORY_CLOUD_ONLY
    )
    assert [m["content"] for m in sent] == ["Q1", "R1"], (
        "en double mémoire, le cloud ne voit que ses propres échanges"
    )
    assert len(history) == 4, "l'historique de l'app reste intact"


def test_history_for_backend_local_keeps_everything():
    """Filtre asymétrique (ADR-22) : le local ne quitte jamais la
    machine, il garde tout, même en double mémoire."""
    history = [
        poc.history_entry("user", "Q1", "mistral"),
        poc.history_entry("assistant", "R1", "mistral"),
        poc.history_entry("user", "Q2", "ollama"),
    ]
    sent = poc.history_for_backend(
        history, "ollama", poc.CLOUD_HISTORY_CLOUD_ONLY
    )
    assert [m["content"] for m in sent] == ["Q1", "R1", "Q2"]


def test_history_for_backend_full_mode_sends_all():
    """Mode tout partager : comportement historique, tout part."""
    history = [
        poc.history_entry("user", "Q1", "ollama"),
        poc.history_entry("assistant", "R1", "ollama"),
    ]
    sent = poc.history_for_backend(
        history, "mistral", poc.CLOUD_HISTORY_FULL
    )
    assert [m["content"] for m in sent] == ["Q1", "R1"]


def test_history_for_backend_unknown_entries_excluded_from_cloud():
    """Entrées sans backend (jamais créées depuis S1) : exclues du
    cloud par prudence (fail-safe)."""
    history = [
        {"role": "user", "content": "Q0"},
        poc.history_entry("user", "Q1", "mistral"),
    ]
    sent = poc.history_for_backend(
        history, "mistral", poc.CLOUD_HISTORY_CLOUD_ONLY
    )
    assert [m["content"] for m in sent] == ["Q1"]


def test_dispatch_send_passes_filtered_history_to_build_messages():
    """_dispatch_send doit passer l'historique FILTRÉ à build_messages ;
    passer self.history tel quel rendrait le réglage S2 inopérant."""
    source = inspect.getsource(poc.ChatPoc._dispatch_send)
    assert "history_for_backend(self.history, backend" in source, (
        "l'historique doit être filtré par history_for_backend avant l'envoi"
    )
    assert "history_for_backend(self.history, backend, mode), backend" in source, (
        "S4 : l'historique filtré passe ensuite par history_for_api "
        "(version cloud des entrées pseudonymisées)"
    )
    assert "pseudo_context, send_history" in source, (
        "build_messages doit recevoir l'historique filtré, pas self.history"
    )


def test_settings_panel_exposes_history_filter():
    """Le réglage doit être visible dans les paramètres : deux modes
    libellés en clair, persistés dans la config."""
    source = inspect.getsource(poc.ChatPoc._open_models_panel)
    assert "cloud_history_mode" in source
    assert "Double mémoire" in source
    assert "Tout partager" in source


# --- V1.4 S3 (ADR-23) : validation inline OBLIGATOIRE du contexte texte ---

class _FakeSendApp:
    """Fake minimal pour _send : saisie, backend, contexte texte, capture
    des appels (bloc inline vs envoi direct). S4 : config et table de
    pseudonymes (vides par défaut = pseudonymisation désactivée, comme
    le défaut réel de l'app) et signature du bloc étendue aux candidats."""

    def __init__(self, backend="mistral", selected_text="", question="ma question",
                 config=None):
        self.backend = backend
        self.selected_text = selected_text
        self.attached_images = []
        self.blocks = []
        self.dispatched = []
        self.notes = []
        self._busy = False
        self._inline_bar = None
        self.config = config if config is not None else {}
        self._pseudo_table = {}

        class _Entry:
            def get(_self, a, b):
                return question

            def delete(_self, a, b):
                pass

        self.entry = _Entry()

    def _append(self, text, tag):
        self.notes.append(text)

    def _show_inline_validation(self, user_text, elements, pseudo_candidates=None):
        self.blocks.append((user_text, list(elements), list(pseudo_candidates or [])))

    def _cancel_inline_validation(self):
        pass

    def _dispatch_send(self, user_text, backend):
        self.dispatched.append((user_text, backend))


def test_send_text_context_requires_inline_block_in_cloud():
    """S3 : en CLOUD, un message avec un contexte texte SEUL (sélection,
    .txt, .md : aucune image) passe OBLIGATOIREMENT par le bloc inline,
    jamais par un envoi direct."""
    app = _FakeSendApp(backend="mistral", selected_text="CONTENU SECRET")
    poc.ChatPoc._send(app)
    assert len(app.blocks) == 1, "le bloc de validation doit s'afficher"
    assert not app.dispatched, "aucun envoi direct : le message attend le clic"
    assert len(app.blocks[0][1]) == 1, "un seul élément partant : le texte joint"
    assert "texte joint" in app.blocks[0][1][0]
    assert f"{len('CONTENU SECRET')} caractères" in app.blocks[0][1][0]


def test_send_text_context_block_repeats_on_followup():
    """S3 : l'obligation vaut À CHAQUE envoi cloud tant que le joint est
    actif (le contexte est refusionné dans chaque message, y compris les
    questions de suite) : le bloc revient au 2e envoi."""
    app = _FakeSendApp(backend="mistral", selected_text="CONTENU SECRET")
    poc.ChatPoc._send(app)
    poc.ChatPoc._send(app)
    assert len(app.blocks) == 2, (
        "le bloc doit réapparaître à CHAQUE envoi tant que le joint est actif"
    )
    assert not app.dispatched, "aucun envoi n'est parti sans validation"


def test_send_text_context_local_goes_direct():
    """En LOCAL, aucun bloc (rien ne part en ligne) : envoi local direct."""
    app = _FakeSendApp(backend="ollama", selected_text="CONTENU SECRET")
    poc.ChatPoc._send(app)
    assert not app.blocks, "en local, rien à valider : pas de bloc"
    assert app.dispatched == [("ma question", "ollama")]


def test_send_text_only_cloud_goes_direct():
    """Un message TEXTE SEUL en cloud part directement (avec le rappel
    habituel) : la validation ne concerne que les éléments joints."""
    app = _FakeSendApp(backend="mistral", selected_text="")
    poc.ChatPoc._send(app)
    assert not app.blocks
    assert app.dispatched == [("ma question", "mistral")]


def test_send_passes_context_length_to_elements_summary():
    """Source-scan : _send passe bien la taille du contexte texte à
    online_elements_summary ; l'obligation S3 (le TEXTE déclenche le
    bloc) ne doit pas pouvoir régresser en silence. S6 : hors question
    isolée, c'est bien le contexte joint qui alimente le résumé ; en
    question isolée, le contexte ne part pas et ne doit pas y figurer."""
    source = inspect.getsource(poc.ChatPoc._send)
    assert 'online_elements_summary(image_names, len(scan_text))' in source, (
        "la taille du texte scanné (contexte joint, vide en question isolée) "
        "doit alimenter le résumé d'éléments"
    )
    assert 'scan_text = "" if isolated else (self.selected_text or "")' in source, (
        "en question isolée, le contexte ne doit pas déclencher le bloc S3"
    )


def test_online_elements_summary_context_only():
    """S3 : un contexte texte SEUL (aucune image) produit exactement une
    ligne : le texte joint avec sa taille."""
    lines = poc.online_elements_summary([], 500)
    assert len(lines) == 1
    assert "texte joint" in lines[0]
    assert "500 caractères" in lines[0]


# --- V1.4 S3.5 (ADR-24) : panneau Paramètres défilant ---

def test_settings_panel_is_scrollable():
    """S3.5 : le panneau Paramètres vit dans un canvas défilant (le
    Toplevel seul coupait les derniers cadres en bas d'écran)."""
    source = inspect.getsource(poc.ChatPoc._open_models_panel)
    assert "tk.Canvas(window" in source, "canvas de défilement"
    assert "tk.Scrollbar(window" in source, "ascenseur vertical"
    assert "yscrollcommand" in source
    assert "panel = tk.Frame(canvas" in source, (
        "le contenu (cadres, boutons) est embarqué dans le canvas"
    )


def test_settings_panel_height_capped_to_screen():
    """S3.5 : la fenêtre est dimensionnée après construction puis capée
    à la hauteur de l'écran : plus de cadres inaccessibles."""
    source = inspect.getsource(poc.ChatPoc._open_models_panel)
    assert "update_idletasks" in source, "mesure après construction du contenu"
    assert "winfo_screenheight" in source, "caper à la hauteur de l'écran"


def test_settings_panel_mousewheel_bound():
    """S3.5 : la molette fait défiler le panneau (Windows et Linux),
    sans assertion OS en dur."""
    source = inspect.getsource(poc.ChatPoc._open_models_panel)
    assert '"<MouseWheel>"' in source, "molette Windows"
    assert '"<Button-4>"' in source and '"<Button-5>"' in source, (
        "molette Linux (X11)"
    )
    assert "_bind_wheel(window)" in source, "liaison récursive de tous les widgets"


# --- V1.4 S4 (ADR-25) : pseudonymisation déclarative v1 (tranche E09) ---

def test_pseudonymization_enabled_fail_safe_off():
    """S4 : OFF par défaut, et toute valeur inconnue dans config.json
    vaut OFF : jamais de bloc de validation surprise sur une faute de
    frappe (symétrie avec cloud_history_mode)."""
    assert poc.pseudonymization_enabled({}) is False
    assert poc.pseudonymization_enabled({"pseudonymization_enabled": False}) is False
    assert poc.pseudonymization_enabled({"pseudonymization_enabled": "oui"}) is False
    assert poc.pseudonymization_enabled({"pseudonymization_enabled": True}) is True


def test_declared_terms_normalization():
    """S4 : normalisation des termes déclarés : vides ignorés, type
    inconnu -> AUTRE, doublons insensibles à la casse fusionnés
    (le dernier type déclaré gagne), ordre de déclaration conservé."""
    config = {"pseudonymization_terms": [
        {"term": "Jean Dupont", "type": "PERSONNE"},
        {"term": "  ", "type": "PROJET"},
        {"term": "ProjetBoite", "type": "INCONNU"},
        {"term": "jean dupont", "type": "AUTRE"},
    ]}
    assert poc.declared_terms(config) == [
        {"term": "Jean Dupont", "type": "AUTRE"},
        {"term": "ProjetBoite", "type": "AUTRE"},
    ]
    assert poc.declared_terms({}) == []
    assert poc.declared_terms({"pseudonymization_terms": "pas une liste"}) == []


def test_generate_pseudo_format_and_collision():
    """S4 : un pseudo = préfixe du type + '_' + 4 hexa majuscules
    (PERS_3F7A, PROJ_9C21) : plus robuste pour la tokenisation qu'un
    hexa nu ; jamais de collision avec un code déjà pris."""
    import re as _re

    taken = set()
    for _ in range(50):
        pseudo = poc.generate_pseudo("PERSONNE", taken)
        assert _re.fullmatch(r"PERS_[0-9A-F]{4}", pseudo), pseudo
        assert pseudo not in taken
        taken.add(pseudo)
    assert poc.generate_pseudo("TYPE_INCONNU", set()).startswith("VAR_")


def test_apply_pseudonyms_case_and_boundaries():
    """S4 : le remplacement est insensible à la casse, multiple, et
    respecte les frontières de mot : pas de remplacement au milieu d'un
    mot plus long ; un texte sans terme détecté revient inchangé."""
    table = {
        "Jean Dupont": {"pseudo": "PERS_3F7A", "type": "PERSONNE"},
        "ProjetBoite": {"pseudo": "PROJ_9C21", "type": "PROJET"},
    }
    text = "Jean Dupont dit que le projetboite avance, JEAN DUPONT aussi."
    out = poc.apply_pseudonyms(text, table)
    assert out == "PERS_3F7A dit que le PROJ_9C21 avance, PERS_3F7A aussi."
    assert poc.apply_pseudonyms("rien à voir ici", table) == "rien à voir ici"
    # frontière de mot : « Dupont » seul n'est PAS « Jean Dupont »
    assert "Dupont" in poc.apply_pseudonyms("Bonjour Dupont", table)


def test_pseudo_declaration_lines_never_reveal_terms():
    """S4 : la déclaration envoyée au cloud préserve le TYPE de l'entité
    (le modèle garde la cohérence grammaticale) sans JAMAIS révéler la
    valeur réelle."""
    table = {
        "Jean Dupont": {"pseudo": "PERS_3F7A", "type": "PERSONNE"},
        "ProjetBoite": {"pseudo": "PROJ_9C21", "type": "PROJET"},
    }
    lines = poc.pseudo_declaration_lines(table)
    joined = "\n".join(lines)
    assert "PERS_3F7A" in joined and "PROJ_9C21" in joined
    assert "personne" in joined and "projet" in joined
    assert "Jean" not in joined and "Dupont" not in joined and "Boite" not in joined
    assert poc.pseudo_declaration_lines({}) == []


def test_translate_pseudonyms_roundtrip_variants():
    """S4 : la traduction inverse tolère les variations du modèle :
    casse, séparateur espace ou tiret, underscore oublié."""
    table = {"Jean Dupont": {"pseudo": "PERS_3F7A", "type": "PERSONNE"}}
    for variant in ("PERS_3F7A", "pers_3f7a", "PERS 3F7A", "PERS-3F7A", "PERS3F7A"):
        translated, failures = poc.translate_pseudonyms(
            f"{variant} peut venir demain.", table
        )
        assert translated == "Jean Dupont peut venir demain.", variant
        assert failures == [], variant


def test_translate_pseudonyms_visible_failures():
    """S4 : un code que la traduction ne reconnaît pas (séparateur
    exotique, ex « PROJ.9C21 ») reste dans la réponse et est rapporté
    en échec VISIBLE avec le morceau exact vu et le terme masqué :
    jamais de remplacement raté silencieux."""
    table = {"ProjetBoite": {"pseudo": "PROJ_9C21", "type": "PROJET"}}
    translated, failures = poc.translate_pseudonyms(
        "Le PROJ.9C21 avance bien.", table
    )
    assert "ProjetBoite" not in translated
    assert len(failures) == 1
    assert failures[0]["pseudo"] == "PROJ_9C21"
    assert failures[0]["term"] == "ProjetBoite"
    assert failures[0]["seen"] == "PROJ.9C21"


def test_build_messages_pseudo_notes_in_last_user_message():
    """S4 : la déclaration des pseudonymes voyage dans le DERNIER message
    user, comme le contexte joint (le message system est ignoré dès que
    l'historique grandit : même constat), et avant le texte joint."""
    messages = poc.build_messages(
        "CONTENU JOINT", [], "question", pseudo_notes=["NOTE PSEUDO"]
    )
    assert messages[0]["role"] == "system"
    assert "NOTE PSEUDO" not in messages[0]["content"]
    last = messages[-1]["content"]
    assert "NOTE PSEUDO" in last
    assert "CONTENU JOINT" in last
    assert last.index("NOTE PSEUDO") < last.index("CONTENU JOINT")


def test_history_entry_cloud_content_only_when_different():
    """S4 : la clé locale cloud_content n'est posée QUE si la version
    cloud diffère du contenu réel : les échanges non pseudonymisés
    gardent exactement la forme S1."""
    entry = poc.history_entry("user", "texte réel", "mistral", cloud_content="PSEUDO_X1")
    assert entry["cloud_content"] == "PSEUDO_X1"
    assert entry["content"] == "texte réel"
    entry = poc.history_entry("user", "texte", "mistral")
    assert "cloud_content" not in entry
    entry = poc.history_entry("user", "texte", "mistral", cloud_content="texte")
    assert "cloud_content" not in entry


def test_history_for_api_swaps_cloud_content_for_mistral():
    """S4 : vue API de l'historique. Le cloud reçoit la version
    pseudonymisée (cloud_content) : le terme réel ne re-quitte jamais
    la machine ; le local et les entrées sans cloud_content reçoivent
    le contenu réel."""
    history = [
        poc.history_entry("user", "Jean Dupont", "mistral", cloud_content="PERS_3F7A"),
        poc.history_entry("assistant", "réponse claire", "mistral"),
        poc.history_entry("user", "local", "ollama"),
    ]
    cloud = poc.history_for_api(history, "mistral")
    assert [m["content"] for m in cloud] == [
        "PERS_3F7A", "réponse claire", "local",
    ]
    assert all(set(m) == {"role", "content"} for m in cloud)
    local = poc.history_for_api(history, "ollama")
    assert [m["content"] for m in local] == [
        "Jean Dupont", "réponse claire", "local",
    ]


def test_pending_pseudonyms_detection_and_counts():
    """S4 : un candidat = terme déclaré, switch ON, détecté dans la
    question OU le texte joint, pas encore en table ; count = occurrences
    cumulées ; deux termes -> deux pseudos distincts du bon préfixe."""
    config = {
        "pseudonymization_enabled": True,
        "pseudonymization_terms": [
            {"term": "Jean Dupont", "type": "PERSONNE"},
            {"term": "ProjetBoite", "type": "PROJET"},
        ],
    }
    cands = poc.pending_pseudonyms(
        config, {}, "Parle de Jean Dupont et jean dupont",
        "Le ProjetBoite avance",
    )
    assert [c["count"] for c in cands] == [2, 1]
    assert cands[0]["pseudo"].startswith("PERS_")
    assert cands[1]["pseudo"].startswith("PROJ_")
    assert cands[0]["pseudo"] != cands[1]["pseudo"]
    # déjà en table : plus aucun candidat (même pseudo pour toute la
    # conversation, jamais de nouvelle proposition)
    table = {c["term"]: {"pseudo": c["pseudo"], "type": c["type"]} for c in cands}
    assert poc.pending_pseudonyms(
        config, table, "Parle de Jean Dupont", "ProjetBoite encore"
    ) == []


def test_pending_pseudonyms_requires_switch_and_match():
    """S4 : sans switch, ou sans terme détecté dans la question ni le
    joint, aucun candidat : la validation inline reste réservée à ce
    qui part réellement."""
    config = {"pseudonymization_enabled": True,
              "pseudonymization_terms": [{"term": "Jean Dupont", "type": "PERSONNE"}]}
    assert poc.pending_pseudonyms(
        {"pseudonymization_enabled": False, "pseudonymization_terms": [
            {"term": "Jean Dupont", "type": "PERSONNE"}]},
        {}, "Parle de Jean Dupont", "",
    ) == []
    assert poc.pending_pseudonyms(config, {}, "rien de sensible", "") == []


def test_send_pseudo_candidates_show_block():
    """S4 : en cloud avec la pseudonymisation activée, un message dont la
    question contient un terme protégé passe OBLIGATOIREMENT par le bloc
    inline (validation par terme AVANT envoi), même sans élément joint."""
    config = {
        "pseudonymization_enabled": True,
        "pseudonymization_terms": [{"term": "ProjetBoite", "type": "PROJET"}],
    }
    app = _FakeSendApp(
        backend="mistral", question="Ou en est ProjetBoite ?", config=config,
    )
    poc.ChatPoc._send(app)
    assert len(app.blocks) == 1, "le bloc de validation S4 doit s'afficher"
    assert not app.dispatched, "aucun envoi direct : le message attend le clic"
    candidates = app.blocks[0][2]
    assert len(candidates) == 1
    assert candidates[0]["term"] == "ProjetBoite"
    assert candidates[0]["pseudo"].startswith("PROJ_")


def test_send_pseudo_disabled_no_candidates():
    """S4 : switch OFF (défaut) : même un message chargé en termes
    protégés part directement, sans bloc de pseudonymisation."""
    app = _FakeSendApp(
        backend="mistral", question="Ou en est ProjetBoite ?",
        config={"pseudonymization_terms": [{"term": "ProjetBoite", "type": "PROJET"}]},
    )
    poc.ChatPoc._send(app)
    assert not app.blocks
    assert app.dispatched == [("Ou en est ProjetBoite ?", "mistral")]


def test_resolve_inline_validation_fills_table_cloud_only():
    """S4 : seuls les candidats COCHÉS d'une validation CLOUD entrent dans
    la table de la conversation (le pseudo proposé devient définitif) ;
    en local rien ne sort, la table n'est pas touchée."""

    class _FakeVar:
        def __init__(self, value):
            self._value = value

        def get(self):
            return self._value

    class _FakeResolveApp:
        def __init__(self, checked):
            self._busy = False
            self._inline_bar = object()
            self._inline_pseudo = [
                {"candidate": {"term": "Jean Dupont", "type": "PERSONNE",
                                "pseudo": "PERS_3F7A"}, "var": _FakeVar(True)},
                {"candidate": {"term": "ProjetBoite", "type": "PROJET",
                                "pseudo": "PROJ_9C21"}, "var": _FakeVar(checked)},
            ]
            self._pseudo_table = {}
            self.notes = []
            self.dispatched = []

        def _append(self, text, tag):
            self.notes.append(text)

        def _cancel_inline_validation(self):
            self._inline_bar = None
            self._inline_pseudo = None

        def _dispatch_send(self, user_text, backend):
            self.dispatched.append((user_text, backend))

    cloud = _FakeResolveApp(checked=False)
    poc.ChatPoc._resolve_inline_validation(cloud, "question", "mistral")
    assert set(cloud._pseudo_table) == {"Jean Dupont"}, (
        "le candidat décoché ne doit PAS entrer dans la table"
    )
    assert cloud._pseudo_table["Jean Dupont"]["pseudo"] == "PERS_3F7A"
    assert any("PERS_3F7A" in n for n in cloud.notes), (
        "le remplacement validé est annoncé dans le fil"
    )
    assert cloud.dispatched == [("question", "mistral")]

    local = _FakeResolveApp(checked=True)
    poc.ChatPoc._resolve_inline_validation(local, "question", "ollama")
    assert local._pseudo_table == {}, (
        "en local rien ne sort : la table n'est pas remplie"
    )
    assert local.dispatched == [("question", "ollama")]


def test_dispatch_send_pseudonymized_flow():
    """S4 : source-scan du flux d'envoi pseudonymisé : la question et le
    contexte partent pseudonymisés, la déclaration voyage dans le
    dernier message user, l'historique garde le texte réel en local et
    la version pseudonymisée en cloud_content."""
    source = inspect.getsource(poc.ChatPoc._dispatch_send)
    assert "apply_pseudonyms(user_text" in source, (
        "la question envoyée au cloud doit être pseudonymisée"
    )
    assert "apply_pseudonyms(\n                    pseudo_context" in source, (
        "le texte joint doit être pseudonymisé lui aussi (quand il part : "
        "en question isolée, pseudo_context est vide, ADR-29)"
    )
    assert "pseudo_notes=pseudo_notes" in source, (
        "la déclaration des pseudonymes doit partir dans le payload"
    )
    assert "cloud_content=pseudo_user_text" in source, (
        "l'historique doit garder la version cloud de la question"
    )
    assert "history_for_backend(self.history, backend, mode), backend" in source, (
        "l'historique filtré passe par la vue API (cloud_content)"
    )
    assert "Envoi pseudonymisé au cloud" in source, (
        "chaque envoi pseudonymisé doit être annoncé dans le fil"
    )


def test_dispatch_send_translates_reply_and_shows_failures():
    """S4 : source-scan du retour : la réponse cloud est retraduite en
    local, la version brute repart en cloud_content (cohérence du
    modèle), et les échecs de remapping sont affichés en VISIBLE."""
    source = inspect.getsource(poc.ChatPoc._dispatch_send)
    assert "translate_pseudonyms(" in source, (
        "la réponse du cloud doit être retraduite avant affichage"
    )
    assert "cloud_content=reply_cloud" in source, (
        "la réponse brute (pseudonymes inclus) doit rester la version cloud"
    )
    assert "non retraduit" in source, (
        "un échec de remapping doit être affiché, jamais silencieux"
    )
    assert "on_chunk=None if (images or pseudo_active) else on_chunk" in source, (
        "pas de streaming quand la pseudonymisation est active : aucun "
        "pseudonyme ne doit s'afficher avant la traduction"
    )


def test_settings_panel_pseudonymization_frame():
    """S4 : le cadre Pseudonymisation des paramètres expose le switch
    (persisté), la saisie de termes avec leur type, la suppression, et
    tout est persisté dans la config."""
    source = inspect.getsource(poc.ChatPoc._open_models_panel)
    assert "Pseudonymisation cloud (E09-v1)" in source, "cadre visible"
    assert "pseudonymization_enabled=pseudo_var.get()" in source, (
        "le switch est persisté dans la config"
    )
    assert "pseudonymization_terms=merged" in source, (
        "les termes déclarés sont persistés dans la config"
    )
    assert "PSEUDO_TYPE_PREFIXES" in source, "choix du type parmi les types connus"
    assert "rebuild_pseudo_terms()" in source, "la liste se reconstruit à chaque modif"


# ==================== S4.1 : détection floue (ADR-26) ====================


def test_match_fold_neutralizes_case_accents_separators():
    """S4.1 : la forme de comparaison neutralise casse, accents,
    séparateurs multiples et ponctuation : « Jéan  DUPONT »,
    « jean dupont » et « JEAN-DUPONT » partagent la même forme."""
    assert poc.match_fold("Jéan  DUPONT") == "jean dupont"
    assert poc.match_fold("jean dupont") == "jean dupont"
    assert poc.match_fold("JEAN-DUPONT") == "jean dupont"
    assert poc.match_fold("ProjetBoite") == "projetboite"
    assert poc.match_fold("Projet, Boite !") == "projet boite"


def test_damerau_levenshtein_distances():
    """S4.1 : distances de référence : kitten/sitting = 3, et la
    transposition (la coquille la plus fréquente) compte pour 1,
    c'est tout l'intérêt de Damerau-Levenshtein sur Levenshtein."""
    assert poc.damerau_levenshtein("kitten", "sitting") == 3
    assert poc.damerau_levenshtein("algorithme", "algorihtme") == 1
    assert poc.damerau_levenshtein("ca", "ac") == 1
    assert poc.damerau_levenshtein("projetboite", "projetboite") == 0
    assert poc.damerau_levenshtein("", "abc") == 3


def test_damerau_levenshtein_cutoff_sentinel():
    """S4.1 : le cutoff est une sentinelle de performance : au-delà
    du seuil (écart de longueur manifeste ou ligne dépassée), la
    réponse est cutoff+1 sans finir le calcul."""
    assert poc.damerau_levenshtein("projetboite", "avance", cutoff=2) == 3
    assert poc.damerau_levenshtein("ab", "abcdefgh", cutoff=2) == 3
    assert poc.damerau_levenshtein("projetboite", "projectboite", cutoff=2) == 1


def test_fuzzy_threshold_by_term_length():
    """S4.1 : tolérance adaptative : 0 sous 5 caractères (pas de faux
    positifs sur les mots courts), 1 de 5 à 8, 2 à partir de 9."""
    assert poc.fuzzy_threshold(4) == 0
    assert poc.fuzzy_threshold(5) == 1
    assert poc.fuzzy_threshold(8) == 1
    assert poc.fuzzy_threshold(9) == 2
    assert poc.fuzzy_threshold(30) == 2


def test_find_term_occurrences_exact_and_positions():
    """S4.1 : les occurrences exactes gardent leurs positions et une
    distance 0 ; la casse ne change rien ; un texte sans le terme ne
    détecte rien."""
    occs = poc.find_term_occurrences(
        "Jean Dupont vient, JEAN DUPONT part", "Jean Dupont"
    )
    assert [(o["start"], o["end"], o["distance"]) for o in occs] == [
        (0, 11, 0), (19, 30, 0),
    ]
    assert poc.find_term_occurrences("rien à voir", "Jean Dupont") == []


def test_find_term_occurrences_accent_costs_nothing():
    """S4.1 (retour terrain S4) : un accent oublié ou une casse
    différente est reconnu à distance 0 : la comparaison se fait sur
    la forme pliée, l'accent ne doit JAMAIS faire passer un terme."""
    occs = poc.find_term_occurrences("Parle de Berengere Dubois", "Bérengère Dubois")
    assert len(occs) == 1
    assert occs[0]["seen"] == "Berengere Dubois"
    assert occs[0]["distance"] == 0


def test_find_term_occurrences_typo_and_inserted_space():
    """S4.1 : une coquille (ProjectBoite, distance 1) et un espace
    inséré dans le terme (Projet Boite) sont reconnus, avec la
    distance réelle pour l'affichage."""
    occs = poc.find_term_occurrences("Ou en est ProjectBoite ?", "ProjetBoite")
    assert len(occs) == 1
    assert occs[0]["seen"] == "ProjectBoite"
    assert occs[0]["distance"] == 1
    occs = poc.find_term_occurrences("Ou en est Projet Boite ?", "ProjetBoite")
    assert len(occs) == 1
    assert occs[0]["seen"] == "Projet Boite"


def test_find_term_occurrences_no_fuzzy_on_short_terms():
    """S4.1 : sous 5 caractères, AUCUNE tolérance de faute (« Jeen »
    ne rattrape pas « Jean ») ; la neutralisation casse/accents reste
    active (« Jéan » et « JEAN » sont reconnus, distance 0)."""
    assert poc.find_term_occurrences("Jeen dit", "Jean") == []
    occs = poc.find_term_occurrences("Jéan et JEAN", "Jean")
    assert [o["seen"] for o in occs] == ["Jéan", "JEAN"]
    assert all(o["distance"] == 0 for o in occs)


def test_find_term_occurrences_no_false_positive():
    """S4.1 : pas de faux positif : « Bonjour Dupont » ne détecte pas
    « Jean Dupont » (la distance réelle dépasse le seuil), et « Le
    meeting avance » ne détecte pas « ProjetBoite » malgré un
    voisinage de longueur."""
    assert poc.find_term_occurrences("Bonjour Dupont", "Jean Dupont") == []
    assert poc.find_term_occurrences("Le meeting avance", "ProjetBoite") == []


def test_apply_pseudonyms_replaces_fuzzy_variants():
    """S4.1 : une fois le terme validé (en table), ses variantes
    proches partent codées comme lui : le filet est automatique après
    la validation, la traduction inverse réaffiche le terme réel."""
    table = {"Jean Dupont": {"pseudo": "PERS_3F7A", "type": "PERSONNE"}}
    out = poc.apply_pseudonyms("Jean Dupond a appelé", table)
    assert "PERS_3F7A" in out
    assert "Dupond" not in out
    table2 = {"ProjetBoite": {"pseudo": "PROJ_9C21", "type": "PROJET"}}
    out = poc.apply_pseudonyms("ProjetBoîte ou projetboite ?", table2)
    assert out == "PROJ_9C21 ou PROJ_9C21 ?"


def test_pending_pseudonyms_detects_variant_only():
    """S4.1 (LE bug terrain) : un message qui ne contient QUE la
    variante fautive du terme (jamais la forme exacte) déclenche
    quand même le bloc : rien ne part voilé sans être montré."""
    config = {
        "pseudonymization_enabled": True,
        "pseudonymization_terms": [{"term": "ProjetBoite", "type": "PROJET"}],
    }
    cands = poc.pending_pseudonyms(config, {}, "Ou en est ProjectBoite ?", "")
    assert len(cands) == 1
    assert cands[0]["count"] == 1
    assert cands[0]["samples"] == ["ProjectBoite"]
    # la neutralisation casse seule reste un candidat ordinaire
    cands = poc.pending_pseudonyms(config, {}, "ou en est projetboite ?", "")
    assert len(cands) == 1


def test_pending_pseudonyms_samples_distinct_forms():
    """S4.1 : quand la question mélange forme exacte et variantes, le
    count additionne tout et les samples gardent les formes
    distinctes aperçues (max 3) pour l'affichage des variantes."""
    config = {
        "pseudonymization_enabled": True,
        "pseudonymization_terms": [{"term": "ProjetBoite", "type": "PROJET"}],
    }
    cands = poc.pending_pseudonyms(
        config, {},
        "ProjetBoite et ProjectBoite, sans oublier ProjetBoîte", "",
    )
    assert cands[0]["count"] == 3
    assert set(cands[0]["samples"]) == {"ProjetBoite", "ProjectBoite", "ProjetBoîte"}


def test_show_inline_validation_labels_variants():
    """S4.1 : le bloc de validation affiche les variantes détectées à
    côté du terme proposé, filtrées par la forme pliée : une simple
    différence de casse n'est pas une variante, une coquille oui."""
    source = inspect.getsource(poc.ChatPoc._show_inline_validation)
    assert "variantes détectées" in source
    assert "match_fold" in source


def test_settings_panel_mentions_fuzzy_detection():
    """S4.1 : le cadre Pseudonymisation du panneau Paramètres annonce
    la détection des variantes proches (source-scan du libellé)."""
    source = inspect.getsource(poc.ChatPoc._open_models_panel)
    assert "faute de frappe" in source


# ==================== S5 : transparence ligne + aperçu (ADR-27) ====================


def test_transparency_line_shows_what_leaves():
    """S5 : la ligne permanente affiche ce qui PART (filtre double
    mémoire) : en cloud, « envoyés/total » rappelle que la mémoire
    locale est plus riche ; sans contexte, « aucun contexte »."""
    history = [
        poc.history_entry("user", "Q cloud 1", "mistral"),
        poc.history_entry("assistant", "R cloud 1", "mistral"),
        poc.history_entry("user", "Q local", "ollama"),
        poc.history_entry("assistant", "R local", "ollama"),
        poc.history_entry("user", "Q cloud 2", "mistral"),
    ]
    line = poc.transparency_line(
        "mistral", poc.CLOUD_HISTORY_CLOUD_ONLY, history, 0,
    )
    assert "☁️ CLOUD" in line
    assert "aucun contexte" in line
    assert "3/5 message(s)" in line


def test_transparency_line_local_sees_everything():
    """S5 : le local ne filtre jamais : total affiché sans fraction."""
    history = [
        poc.history_entry("user", "Q cloud", "mistral"),
        poc.history_entry("user", "Q local", "ollama"),
        poc.history_entry("assistant", "R", "ollama"),
    ]
    line = poc.transparency_line(
        "ollama", poc.CLOUD_HISTORY_CLOUD_ONLY, history, 512,
    )
    assert "🖥️ LOCAL" in line
    assert "contexte 512 car." in line
    assert "historique 3 message(s)" in line
    assert "/" not in line.split("historique")[1]


def test_transparency_line_full_mode_no_fraction():
    """S5 : en mode « tout partager », le cloud voit tout : pas de
    fraction non plus."""
    history = [
        poc.history_entry("user", "Q cloud", "mistral"),
        poc.history_entry("user", "Q local", "ollama"),
    ]
    line = poc.transparency_line("mistral", poc.CLOUD_HISTORY_FULL, history, 10)
    assert "historique 2 message(s)" in line
    assert "2/2" not in line


def test_transparency_line_empty_state():
    """S5 : état vide lisible : historique 0, aucun contexte."""
    line = poc.transparency_line(
        "mistral", poc.CLOUD_HISTORY_CLOUD_ONLY, [], 0,
    )
    assert "Prochain envoi" in line
    assert "aucun contexte" in line
    assert "historique 0 message(s)" in line
    assert "clic" in line


def test_transparency_preview_lists_all_parts():
    """S5 : l'aperçu liste chaque élément qui part : prompt système
    actif, historique envoyé avec les contenus, contexte joint,
    images, et la note sur la question."""
    history = [
        poc.history_entry("user", "Q1", "mistral"),
        poc.history_entry("assistant", "R1", "mistral"),
    ]
    lines = poc.transparency_preview_lines(
        "mistral", poc.CLOUD_HISTORY_CLOUD_ONLY, history,
        "contenu du fichier", "Sois bref.",
    )
    joined = "\n".join(lines)
    assert "Aperçu de ce qui part au prochain envoi" in joined
    assert "Prompt système actif" in joined and "Sois bref." in joined
    assert "2 message(s) sur 2 en mémoire" in joined
    assert "[user] Q1" in joined and "[assistant] R1" in joined
    assert "Contexte joint (18 car.)" in joined and "contenu du fichier" in joined
    assert "Images jointes : aucune" in joined
    assert "s'ajoute à ces éléments" in joined


def test_transparency_preview_shows_cloud_versions():
    """S5 (fidélité E08) : pour le cloud, l'aperçu montre les versions
    PSEUDONYMISÉES de l'historique (cloud_content), car ce sont elles
    qui partent, pas les contenus locaux."""
    history = [
        poc.history_entry(
            "user", "Ou en est ProjetBoite ?", "mistral",
            cloud_content="Ou en est PROJ_9C21 ?",
        ),
    ]
    lines = poc.transparency_preview_lines(
        "mistral", poc.CLOUD_HISTORY_CLOUD_ONLY, history, "",
        "Sois bref.",
    )
    joined = "\n".join(lines)
    assert "PROJ_9C21" in joined
    assert "ProjetBoite" not in joined


def test_transparency_preview_respects_filter_and_empties():
    """S5 : l'aperçu respecte le filtre (double mémoire : les échanges
    locaux n'apparaissent pas) et annonce les absences honnêtement."""
    history = [
        poc.history_entry("user", "Q cloud", "mistral"),
        poc.history_entry("user", "Q local", "ollama"),
    ]
    lines = poc.transparency_preview_lines(
        "mistral", poc.CLOUD_HISTORY_CLOUD_ONLY, history, "",
        "Sois bref.",
    )
    joined = "\n".join(lines)
    assert "1 message(s) sur 2 en mémoire" in joined
    assert "Q cloud" in joined
    assert "Q local" not in joined
    # état totalement vide : chaque section le dit
    empty = poc.transparency_preview_lines(
        "ollama", poc.CLOUD_HISTORY_CLOUD_ONLY, [], "", "Sois bref.",
    )
    empty_joined = "\n".join(empty)
    assert "Historique envoyé : vide" in empty_joined
    assert "Contexte joint : aucun" in empty_joined
    assert "Images jointes : aucune" in empty_joined


def test_transparency_preview_pseudo_notes_and_images():
    """S5 : la déclaration des pseudonymes et les images jointes font
    partie de ce qui part : l'aperçu les montre."""
    history = [
        poc.history_entry("user", "Q", "mistral"),
    ]
    lines = poc.transparency_preview_lines(
        "mistral", poc.CLOUD_HISTORY_CLOUD_ONLY, history,
        "contexte", "Sois bref.",
        pseudo_notes=["Convention : PERS_3F7A = un nom de personne masqué."],
        image_names=["capture.png"],
    )
    joined = "\n".join(lines)
    assert "Déclaration des pseudonymes (1 ligne(s))" in joined
    assert "PERS_3F7A = un nom de personne masqué" in joined
    assert "Images jointes : capture.png" in joined


def test_refresh_transparency_updates_label():
    """S5 : _refresh_transparency écrit la ligne calculée dans le label
    permanent (backend, mode, historique, contexte courants)."""

    class FakeLabel:
        def __init__(self):
            self.configured = None

        def config(self, **kwargs):
            self.configured = kwargs.get("text")

    class FakeApp:
        def __init__(self):
            self.backend = "mistral"
            self.config = {}
            self.history = [
                poc.history_entry("user", "Q", "mistral"),
                poc.history_entry("user", "Q locale", "ollama"),
            ]
            self.selected_text = "du texte"
            self.transparency_label = FakeLabel()

    app = FakeApp()
    poc.ChatPoc._refresh_transparency(app)
    assert app.transparency_label.configured == poc.transparency_line(
        "mistral", poc.CLOUD_HISTORY_CLOUD_ONLY, app.history, 8,
    )
    assert "1/2 message(s)" in app.transparency_label.configured


def test_refresh_transparency_tolerant_before_ui():
    """S5 : avant la construction du label (appels pendant le
    démarrage), le refresh ne lève pas."""

    class FakeApp:
        backend = "ollama"
        config = {}
        history = []
        selected_text = ""

    poc.ChatPoc._refresh_transparency(FakeApp())  # ne doit pas lever


def test_show_transparency_preview_pseudonymizes_context():
    """S5 : en cloud avec une table active, l'aperçu montre le contexte
    TEL qu'il partirait (pseudonymisé) et la déclaration des codes :
    fidélité E08, on ne montre pas la version locale."""

    class FakeApp:
        def __init__(self):
            self.backend = "mistral"
            self.config = {}
            self.history = []
            self.selected_text = "Le ProjetBoite avance"
            self.attached_images = [{"name": "cap.png", "b64": "x"}]
            self._pseudo_table = {
                "ProjetBoite": {"pseudo": "PROJ_9C21", "type": "PROJET"},
            }
            self.appended = []

        def _append(self, text, tag):
            self.appended.append((text, tag))

    app = FakeApp()
    poc.ChatPoc._show_transparency_preview(app)
    assert len(app.appended) == 1
    text, tag = app.appended[0]
    assert tag == "meta"
    assert "PROJ_9C21" in text
    assert "ProjetBoite" not in text
    assert "cap.png" in text


def test_show_transparency_preview_local_keeps_plain_context():
    """S5 : en local, le contexte part tel quel (aucune
    pseudonymisation locale) : l'aperçu montre le texte réel."""

    class FakeApp:
        def __init__(self):
            self.backend = "ollama"
            self.config = {}
            self.history = []
            self.selected_text = "Le ProjetBoite avance"
            self.attached_images = []
            self._pseudo_table = {
                "ProjetBoite": {"pseudo": "PROJ_9C21", "type": "PROJET"},
            }
            self.appended = []

        def _append(self, text, tag):
            self.appended.append((text, tag))

    app = FakeApp()
    poc.ChatPoc._show_transparency_preview(app)
    text, _tag = app.appended[0]
    assert "Le ProjetBoite avance" in text


def test_transparency_refresh_wired_to_state_changes():
    """S5 : source-scan : le refresh de la ligne est branché sur chaque
    événement qui change ce qui part (contexte, question envoyée, fin
    de génération, bascule, mode d'historique), et le label est
    cliquable vers l'aperçu."""
    for name in (
        "_set_context", "_switch_backend", "_new_conversation",
        "_forget_last", "_open_models_panel", "_toggle_isolated",
    ):
        source = inspect.getsource(getattr(poc.ChatPoc, name))
        assert "_refresh_transparency" in source, (
            f"{name} doit rafraîchir la ligne de transparence"
        )
    send_source = inspect.getsource(poc.ChatPoc._dispatch_send)
    assert send_source.count("_refresh_transparency") >= 2, (
        "_dispatch_send rafraîchit à l'entrée en mémoire puis à la fin"
    )
    build_source = inspect.getsource(poc.ChatPoc._build_ui)
    assert "transparency_label" in build_source
    assert "_show_transparency_preview" in build_source, (
        "le clic sur la ligne ouvre l'aperçu complet"
    )


# ==================== S4.2 : pseudonymisation de l'historique partagé (ADR-28) ====================


def test_history_for_api_pseudonymizes_shared_local_entries():
    """S4.2 (retour terrain S5) : en « tout partager », un échange LOCAL
    qui cite un terme protégé part au cloud PSEUDONYMISÉ à la volée ;
    la mémoire locale (content réel) n'est jamais modifiée."""
    history = [
        poc.history_entry("user", "L'entreprise ECM compte 12 personnes", "ollama"),
    ]
    table = {"ECM": {"pseudo": "SOC_1A2B", "type": "SOCIETE"}}
    api_view = poc.history_for_api(history, "mistral", table)
    assert api_view[0]["content"] == (
        "L'entreprise SOC_1A2B compte 12 personnes"
    ), "l'entrée locale partagée doit partir codée"
    assert history[0]["content"] == (
        "L'entreprise ECM compte 12 personnes"
    ), "la mémoire locale garde le texte réel, jamais stockée pseudonymisée"


def test_history_for_api_cloud_content_wins_over_flyby():
    """S4.2 : une entrée déjà pseudonymisée (cloud_content) ne subit PAS
    de double traitement : sa version cloud reste prioritaire."""
    history = [
        poc.history_entry(
            "user", "Ou en est ProjetBoite ?", "mistral",
            cloud_content="Ou en est PROJ_9C21 ?",
        ),
    ]
    table = {"ProjetBoite": {"pseudo": "PROJ_9C21", "type": "PROJET"}}
    api_view = poc.history_for_api(history, "mistral", table)
    assert api_view[0]["content"] == "Ou en est PROJ_9C21 ?"


def test_history_for_api_without_table_or_local_unchanged():
    """S4.2 : sans table, ou pour le backend local, rien ne change
    (le local ne filtre ni ne pseudonymise jamais)."""
    history = [
        poc.history_entry("user", "L'entreprise ECM", "ollama"),
        poc.history_entry("assistant", "D'accord sur ECM", "ollama"),
    ]
    no_table = poc.history_for_api(history, "mistral")
    assert [m["content"] for m in no_table] == ["L'entreprise ECM", "D'accord sur ECM"]
    table = {"ECM": {"pseudo": "SOC_1A2B", "type": "SOCIETE"}}
    local_view = poc.history_for_api(history, "ollama", table)
    assert [m["content"] for m in local_view] == (
        ["L'entreprise ECM", "D'accord sur ECM"]
    ), "le local garde tout, la table ne s'applique qu'au cloud"


def test_pending_pseudonyms_detects_term_in_shared_history():
    """S4.2 (LE bug terrain S5) : le terme protégé est cité uniquement
    dans un échange LOCAL partagé ; la question cloud dit « cette
    entreprise » sans le nommer : le candidat DOIT quand même être
    proposé, avec l'origine indiquée."""
    config = {
        "pseudonymization_enabled": True,
        "pseudonymization_terms": [{"term": "ECM", "type": "SOCIETE"}],
    }
    cands = poc.pending_pseudonyms(
        config, {},
        "Combien d'employés dans cette entreprise ?", "",
        shared_texts=["L'entreprise ECM compte 12 personnes"],
    )
    assert len(cands) == 1, (
        "un terme cité uniquement dans l'historique partagé doit déclencher le bloc"
    )
    assert cands[0]["term"] == "ECM"
    assert cands[0]["count"] == 1
    assert cands[0]["shared_count"] == 1
    assert cands[0]["samples"] == ["ECM"]
    assert cands[0]["pseudo"].startswith("SOC_")


def test_pending_pseudonyms_counts_question_and_shared_separately():
    """S4.2 : question ET historique partagé contiennent le terme :
    le count cumule, shared_count ne compte que l'historique."""
    config = {
        "pseudonymization_enabled": True,
        "pseudonymization_terms": [{"term": "ECM", "type": "SOCIETE"}],
    }
    cands = poc.pending_pseudonyms(
        config, {}, "Parle d'ECM", "",
        shared_texts=["ECM a grandi", "Rien ici"],
    )
    assert cands[0]["count"] == 2
    assert cands[0]["shared_count"] == 1


def test_pending_pseudonyms_shared_requires_switch():
    """S4.2 : la détection dans l'historique partagé suit le même
    switch que le reste : coupé = aucune proposition (choix explicite
    de l'utilisateur, cohérent avec S4)."""
    config = {
        "pseudonymization_enabled": False,
        "pseudonymization_terms": [{"term": "ECM", "type": "SOCIETE"}],
    }
    assert poc.pending_pseudonyms(
        config, {}, "n'importe quoi", "", shared_texts=["ECM ici"],
    ) == []


def test_send_detects_shared_history_term_in_full_mode():
    """S4.2 : en cloud « tout partager », un terme présent uniquement
    dans l'historique LOCAL déclenche le bloc inline avant l'envoi :
    rien ne part codé sans validation, rien ne fuit en clair sans
    avoir été montré."""

    class _FakeSharedSendApp(_FakeSendApp):
        def __init__(self, history, config):
            super().__init__(backend="mistral", question="Ou en est cette entreprise ?", config=config)
            self.history = history

    config = {
        "pseudonymization_enabled": True,
        "pseudonymization_terms": [{"term": "ECM", "type": "SOCIETE"}],
        "cloud_history_mode": "full",
    }
    history = [
        poc.history_entry("user", "L'entreprise ECM compte 12 personnes", "ollama"),
    ]
    app = _FakeSharedSendApp(history, config)
    poc.ChatPoc._send(app)
    assert len(app.blocks) == 1, "le bloc doit s'afficher : l'historique part au cloud"
    assert not app.dispatched, "aucun envoi direct : validation d'abord"
    candidates = app.blocks[0][2]
    assert len(candidates) == 1
    assert candidates[0]["term"] == "ECM"
    assert candidates[0]["shared_count"] == 1


def test_send_no_shared_scan_in_double_memory():
    """S4.2 : en double mémoire, l'historique local NE PART PAS au
    cloud : il n'y a rien à scanner, aucun candidat fantôme."""

    class _FakeSharedSendApp(_FakeSendApp):
        def __init__(self, history, config):
            super().__init__(backend="mistral", question="Ou en est cette entreprise ?", config=config)
            self.history = history

    config = {
        "pseudonymization_enabled": True,
        "pseudonymization_terms": [{"term": "ECM", "type": "SOCIETE"}],
        "cloud_history_mode": "cloud_only",
    }
    history = [
        poc.history_entry("user", "L'entreprise ECM compte 12 personnes", "ollama"),
    ]
    app = _FakeSharedSendApp(history, config)
    poc.ChatPoc._send(app)
    assert not app.blocks, "rien ne part au cloud depuis le local : pas de bloc"
    assert app.dispatched, "l'envoi part directement"


def test_dispatch_send_passes_table_to_history_view():
    """S4.2 : source-scan : _dispatch_send passe la table de la
    conversation à history_for_api (pseudonymisation à la volée des
    entrées partagées)."""
    source = inspect.getsource(poc.ChatPoc._dispatch_send)
    assert "_pseudo_table or None" in source, (
        "la table doit voyager jusqu'à history_for_api"
    )


def test_shared_validation_then_flight_is_coded():
    """S4.2 : bout en bout du correctif : Germain valide le terme
    détecté dans l'historique partagé ; l'envoi cloud reçoit
    l'historique local CODÉ et la question telle quelle."""
    table = {"ECM": {"pseudo": "SOC_1A2B", "type": "SOCIETE"}}
    history = [
        poc.history_entry("user", "L'entreprise ECM compte 12 personnes", "ollama"),
        poc.history_entry("assistant", "ECM est en croissance", "ollama"),
        poc.history_entry("user", "Ou en est ProjetBoite ?", "mistral",
                          cloud_content="Ou en est PROJ_9C21 ?"),
    ]
    send_history = poc.history_for_api(
        poc.history_for_backend(history, "mistral", poc.CLOUD_HISTORY_FULL),
        "mistral", table,
    )
    contents = [m["content"] for m in send_history]
    assert contents == [
        "L'entreprise SOC_1A2B compte 12 personnes",
        "SOC_1A2B est en croissance",
        "Ou en est PROJ_9C21 ?",
    ], "partagé codé à la volée, cloud_content prioritaire"


def test_transparency_preview_pseudonymizes_shared_history():
    """S4.2 : l'aperçu S5 montre l'historique partagé TEL qu'il part
    (codé à la volée) : fidélité E08, pas de divergence entre l'aperçu
    et l'envoi réel."""
    history = [
        poc.history_entry("user", "L'entreprise ECM compte 12 personnes", "ollama"),
    ]
    table = {"ECM": {"pseudo": "SOC_1A2B", "type": "SOCIETE"}}
    lines = poc.transparency_preview_lines(
        "mistral", poc.CLOUD_HISTORY_FULL, history, "",
        "Sois bref.", None, None, table,
    )
    joined = "\n".join(lines)
    assert "SOC_1A2B" in joined
    assert "ECM" not in joined, (
        "l'aperçu ne doit pas montrer le terme réel pour ce qui part codé"
    )


def test_inline_validation_labels_shared_origin():
    """S4.2 : source-scan : le Checkbutton du bloc annonce les
    occurrences trouvées dans l'historique partagé (la question peut
    ne pas contenir le terme, retour terrain S5)."""
    source = inspect.getsource(poc.ChatPoc._show_inline_validation)
    assert "shared_count" in source
    assert "historique" in source


# ==================== S6 : question isolée (ADR-29) ====================


def test_transparency_line_isolated_says_nothing_leaves():
    """S6 : question isolée armée -> la ligne permanente ne compte plus
    les éléments qui ne partiront pas : elle le dit en clair, pour le
    cloud comme pour le local."""
    history = [
        poc.history_entry("user", "Q cloud", "mistral"),
        poc.history_entry("user", "Q locale", "ollama"),
    ]
    line = poc.transparency_line(
        "mistral", poc.CLOUD_HISTORY_FULL, history, 512, isolated=True,
    )
    assert "question isolée" in line
    assert "aucun contexte" in line
    assert "aucun historique" in line
    assert "512" not in line, "le contexte ne part pas : sa taille disparaît"
    assert "2" not in line.split("isolée")[1], (
        "l'historique ne part pas : plus de compteur de messages"
    )


def test_transparency_line_isolated_off_by_default():
    """S6 : sans le drapeau, la ligne garde son comportement S5 (le
    paramètre isolated ne change rien par défaut)."""
    history = [
        poc.history_entry("user", "Q cloud", "mistral"),
        poc.history_entry("user", "Q locale", "ollama"),
    ]
    line = poc.transparency_line("mistral", poc.CLOUD_HISTORY_FULL, history, 512)
    assert "question isolée" not in line
    assert "contexte 512 car." in line
    assert "historique 2 message(s)" in line


def test_transparency_preview_isolated_omits_history_and_context():
    """S6 : l'aperçu reste fidèle à l'envoi réel (E08) : question isolée
    -> historique vide, contexte absent, ligne dédiée ; le contenu
    mémorisé ne doit PAS apparaître."""
    history = [poc.history_entry("user", "QUESTION MEMORISEE", "mistral")]
    lines = poc.transparency_preview_lines(
        "mistral", poc.CLOUD_HISTORY_FULL, history, "CONTEXT-secret",
        "Sois bref.", None, None, None, isolated=True,
    )
    joined = "\n".join(lines)
    assert "Mode question isolée" in joined
    assert "Historique envoyé : vide" in joined
    assert "Contexte joint : aucun" in joined
    assert "QUESTION MEMORISEE" not in joined, (
        "l'historique ne part pas : il ne doit pas s'afficher"
    )
    assert "CONTEXT-secret" not in joined, (
        "le contexte ne part pas : il ne doit pas s'afficher"
    )


def test_refresh_transparency_passes_isolated_flag():
    """S6 : le refresh de la ligne propage l'état isolé : armé, la
    ligne permanente affiche « question isolée »."""

    class FakeLabel:
        def __init__(self):
            self.configured = None

        def config(self, **kwargs):
            self.configured = kwargs.get("text")

    class FakeApp:
        def __init__(self):
            self.backend = "mistral"
            self.config = {}
            self.history = [poc.history_entry("user", "Q", "mistral")]
            self.selected_text = "du texte"
            self.isolated_mode = True
            self.transparency_label = FakeLabel()

    app = FakeApp()
    poc.ChatPoc._refresh_transparency(app)
    assert "question isolée" in app.transparency_label.configured


def test_toggle_isolated_updates_button_note_and_transparency():
    """S6 : le clic 📍 arme/désarme le mode, met à jour le bouton (état
    visible), annonce le changement dans le fil et rafraîchit la ligne
    de transparence."""

    class FakeButton:
        def __init__(self):
            self.configured = None

        def config(self, **kwargs):
            self.configured = kwargs

    class FakeApp:
        def __init__(self):
            self.isolated_mode = False
            self.isolated_btn = FakeButton()
            self.notes = []
            self.refreshed = 0

        def _append(self, text, tag):
            self.notes.append(text)

        def _refresh_isolated_button(self):
            poc.ChatPoc._refresh_isolated_button(self)

        def _refresh_transparency(self):
            self.refreshed += 1

    app = FakeApp()
    poc.ChatPoc._toggle_isolated(app)
    assert app.isolated_mode is True, "le 1er clic arme le mode"
    assert app.isolated_btn.configured.get("text") == "📍 Question isolée : ACTIVE"
    assert app.isolated_btn.configured.get("bg") == poc.ACCENT
    assert any("activée" in note for note in app.notes)
    assert app.refreshed == 1, "la ligne de transparence suit le toggle"

    poc.ChatPoc._toggle_isolated(app)
    assert app.isolated_mode is False, "le 2e clic désarme le mode (sticky)"
    assert app.isolated_btn.configured.get("text") == "📍 Question isolée"
    assert any("désactivée" in note for note in app.notes)


def test_refresh_isolated_button_tolerant_before_ui():
    """S6 : avant la construction du bouton (appels pendant le
    démarrage), le refresh ne lève pas."""

    class FakeApp:
        isolated_mode = True

    poc.ChatPoc._refresh_isolated_button(FakeApp())  # ne doit pas lever


def test_send_isolated_skips_context_block_and_history_scan():
    """S6 : armée, une question cloud avec un contexte joint contenant
    un terme protégé ne déclenche NI le bloc S3 (le contexte ne part
    pas) NI le scan S4 : l'envoi part direct. Non armée, le bloc
    revient (contraste : l'obligation S3 est intacte hors mode isolé)."""
    config = {
        "pseudonymization_enabled": True,
        "pseudonymization_terms": [
            {"term": "ECM", "type": "SOCIETE"},
        ],
    }
    app = _FakeSendApp(
        backend="mistral", selected_text="CONTENU SECRET ECM", config=config,
    )
    app.isolated_mode = True
    poc.ChatPoc._send(app)
    assert not app.blocks, (
        "question isolée : le contexte ne part pas, pas de bloc S3"
    )
    assert not app.blocks and app.dispatched, "l'envoi part direct"

    app2 = _FakeSendApp(
        backend="mistral", selected_text="CONTENU SECRET ECM", config=config,
    )
    poc.ChatPoc._send(app2)
    assert len(app2.blocks) == 1, (
        "hors mode isolé, le contexte texte déclenche toujours le bloc S3"
    )
    assert not app2.dispatched


def test_send_isolated_still_scans_question_for_pseudonyms():
    """S6 : la question, elle, part toujours : un terme protégé dans la
    question doit toujours être proposé par le bloc S4, même isolé."""
    config = {
        "pseudonymization_enabled": True,
        "pseudonymization_terms": [
            {"term": "ECM", "type": "SOCIETE"},
        ],
    }
    app = _FakeSendApp(
        backend="mistral", selected_text="", question="parle-moi d'ECM",
        config=config,
    )
    app.isolated_mode = True
    poc.ChatPoc._send(app)
    assert len(app.blocks) == 1, (
        "la question part au cloud : le terme doit être proposé"
    )
    candidates = app.blocks[0][2]
    assert candidates and candidates[0]["term"] == "ECM"
    assert app.blocks[0][1] == [], "aucun élément joint ne part"
    assert not app.dispatched, "l'envoi attend la validation du bloc"


def test_send_isolated_local_goes_direct():
    """S6 : en local isolé, envoi direct (rien à valider), comme
    d'habitude : le mode change ce qui est envoyé, pas la validation."""
    app = _FakeSendApp(backend="ollama", selected_text="CONTENU SECRET")
    app.isolated_mode = True
    poc.ChatPoc._send(app)
    assert not app.blocks
    assert app.dispatched == [("ma question", "ollama")]


def test_dispatch_send_isolated_sends_no_history_nor_context():
    """S6 : source-scan : _dispatch_send envoie un historique VIDE et
    exclut le contexte quand le mode isolé est armé ; la trace debug le
    dit pour le diagnostic terrain."""
    source = inspect.getsource(poc.ChatPoc._dispatch_send)
    assert "send_history = []" in source, (
        "question isolée : aucun message d'historique ne doit partir"
    )
    assert 'pseudo_context = "" if isolated else self.selected_text' in source, (
        "question isolée : le contexte ne doit pas partir, même pseudonymisé"
    )
    assert "question isolée (aucun historique envoyé)" in source, (
        "la trace debug doit distinguer un envoi isolé"
    )


def test_show_transparency_preview_isolated_shows_empty_send():
    """S6 : clic sur la ligne S5 en mode isolé -> l'aperçu montre
    l'envoi réel : historique vide, contexte absent, ligne dédiée ; le
    contenu local ne doit pas fuir dans l'aperçu."""

    class FakeApp:
        def __init__(self):
            self.backend = "mistral"
            self.config = {}
            self.history = [poc.history_entry("user", "QUESTION MEMORISEE", "mistral")]
            self.selected_text = "CONTEXT-secret"
            self.attached_images = []
            self._pseudo_table = {}
            self.isolated_mode = True
            self.appended = []

        def _append(self, text, tag):
            self.appended.append((text, tag))

    app = FakeApp()
    poc.ChatPoc._show_transparency_preview(app)
    text, tag = app.appended[0]
    assert tag == "meta"
    assert "Mode question isolée" in text
    assert "Historique envoyé : vide" in text
    assert "Contexte joint : aucun" in text
    assert "QUESTION MEMORISEE" not in text
    assert "CONTEXT-secret" not in text


def test_build_ui_has_isolated_toggle():
    """S6 : source-scan : le bouton 📍 existe dans la barre outils et
    pointe vers _toggle_isolated."""
    source = inspect.getsource(poc.ChatPoc._build_ui)
    assert "📍 Question isolée" in source
    assert "_toggle_isolated" in source


def test_isolated_mode_never_persisted():
    """S6 : l'état isolé est de SESSION uniquement : aucune méthode qui
    écrit config.json ne doit le mentionner (impact config.json :
    AUCUN, comme annoncé pour le test terrain)."""
    for _name, method in inspect.getmembers(poc.ChatPoc, inspect.isfunction):
        source = inspect.getsource(method)
        if "save_config(" in source:
            assert "isolated" not in source, (
                f"{_name} écrit la config : l'état isolé n'y a pas sa place"
            )
    from mistraldepoche import config as config_module
    config_source = inspect.getsource(config_module)
    assert "isolated" not in config_source, (
        "le module config ne connaît pas l'état isolé (jamais persisté)"
    )
