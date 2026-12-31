import inspect
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mistraldepoche import single_instance


def _relay_in(monkeypatch, tmp_path):
    relay = tmp_path / "instance-relay.json"
    monkeypatch.setattr(single_instance, "relay_path", lambda: relay)
    return relay


def test_forward_launch_writes_file_request(monkeypatch, tmp_path):
    """ADR-20 : le 2e lancement avec fichier (clic droit) écrit le chemin
    demandé dans le relais, en JSON, accents compris."""
    relay = _relay_in(monkeypatch, tmp_path)
    ok, error = single_instance.forward_launch("C:\\tmp\\rapport été.pdf")
    assert ok and error == "", f"le relais doit etre ecrit : {error}"
    payload = json.loads(relay.read_text(encoding="utf-8"))
    assert payload == {"file": "C:\\tmp\\rapport été.pdf"}, (
        "le chemin du fichier clic droit doit partir tel quel vers la fenêtre existante"
    )


def test_forward_launch_without_file_writes_null(monkeypatch, tmp_path):
    """2e lancement SANS fichier (double démarrage) : le relais porte
    file=null, la fenêtre existante se contente de passer devant."""
    relay = _relay_in(monkeypatch, tmp_path)
    ok, error = single_instance.forward_launch(None)
    assert ok and error == ""
    payload = json.loads(relay.read_text(encoding="utf-8"))
    assert payload == {"file": None}


def test_forward_launch_replaces_stale_relay(monkeypatch, tmp_path):
    """Un reste de lancement précédent ne doit jamais être lu comme une
    nouvelle demande : le relais repart d'un fichier neuf."""
    relay = _relay_in(monkeypatch, tmp_path)
    relay.write_text('{"file": "ANCIEN.pdf"}', encoding="utf-8")
    ok, error = single_instance.forward_launch("NOUVEAU.pdf")
    assert ok and error == ""
    payload = json.loads(relay.read_text(encoding="utf-8"))
    assert payload == {"file": "NOUVEAU.pdf"}, (
        "l'ancienne demande doit etre ecrasee, pas conservee"
    )


def test_consume_relay_without_request_returns_none(monkeypatch, tmp_path):
    _relay_in(monkeypatch, tmp_path)
    payload, error = single_instance.consume_relay()
    assert payload is None and error == ""


def test_consume_relay_reads_then_deletes(monkeypatch, tmp_path):
    """La 1re instance lit la demande ET supprime le relais : une même
    demande ne doit jamais etre jouee deux fois."""
    relay = _relay_in(monkeypatch, tmp_path)
    single_instance.forward_launch("C:\\tmp\\note.txt")
    payload, error = single_instance.consume_relay()
    assert error == ""
    assert payload == {"file": "C:\\tmp\\note.txt"}
    assert not relay.exists(), "le relais consomme doit etre supprime"
    payload2, error2 = single_instance.consume_relay()
    assert payload2 is None and error2 == "", "rien a relire apres consommation"


def test_consume_relay_invalid_json_is_consumed_not_looped(monkeypatch, tmp_path):
    """Contenu corrompu : le fichier est quand meme supprime (sinon
    l'erreur serait rejouee a chaque poll de 500 ms)."""
    relay = _relay_in(monkeypatch, tmp_path)
    relay.write_text("{{{ pas du json", encoding="utf-8")
    payload, error = single_instance.consume_relay()
    assert payload is None and "invalide" in error, (
        "le contenu pourri doit donner une erreur lisible"
    )
    assert not relay.exists(), (
        "un relais invalide doit etre supprime pour ne pas boucler"
    )


def test_acquire_instance_lock_declares_explicit_prototypes():
    """Convention du projet : prototypes ctypes explicites (argtypes ET
    restype), WinDLL en use_last_error pour lire GetLastError proprement
    (leçon du repli hook mort en 64 bits, 31/12)."""
    source = inspect.getsource(single_instance.acquire_instance_lock)
    assert "use_last_error=True" in source, (
        " GetLastError doit etre lu via use_last_error, pas une valeur ciblee"
    )
    assert "CreateMutexW.argtypes" in source, "argtypes explicites requis"
    assert "CreateMutexW.restype = ctypes.c_void_p" in source, (
        "le handle doit etre un pointeur natif (64 bits), pas un int 32"
    )
    assert "c_wchar_p" in source, "le nom du mutex passe en wchar"
    assert "CloseHandle.argtypes" in source, (
        "CloseHandle doit aussi avoir son prototype explicite"
    )
    assert "ERROR_ALREADY_EXISTS" in source, (
        "la detection de 2e instance passe par ERROR_ALREADY_EXISTS"
    )


def test_acquire_instance_lock_roundtrip():
    """Sur Windows : le 1er appel pose le verrou, le 2e rend
    already-running (et ferme son handle). Hors Windows : pas de verrou,
    l'app demarre toujours."""
    if os.name != "nt":
        lock, error = single_instance.acquire_instance_lock()
        assert lock == "not-windows" and error == ""
        return
    handle1, error1 = single_instance.acquire_instance_lock()
    assert handle1 and error1 == "", "le 1er lancement doit obtenir le verrou"
    try:
        handle2, error2 = single_instance.acquire_instance_lock()
        assert handle2 is None and error2 == "already-running", (
            "le 2e lancement doit etre detecte, pas silencieux"
        )
    finally:
        single_instance.release_instance_lock(handle1)


def test_release_instance_lock_tolerant():
    """Le relecement ne doit jamais lever, quel que soit l'environnement :
    handle vide, sentinelle hors Windows, handle inconnu."""
    single_instance.release_instance_lock(None)
    single_instance.release_instance_lock("not-windows")
    if os.name == "nt":
        single_instance.release_instance_lock(0)
