"""Garde mono-instance (ADR-20, décision Germain 31/12).

Le défaut historique « une nouvelle fenêtre à chaque lancement »
(E03, alors accepté) est révoqué : deux fenêtres simultanées créaient
quatre familles de problèmes observées dans les logs du 31/12 (le
raccourci global n'appartient qu'à une instance, contexte et historique
séparés par fenêtre, écritures concurrentes dans debug.log et
config.json, double charge Ollama).

Mécanisme :
- 1re instance : tient un mutex nommé Windows pendant toute sa vie et
  surveille toutes les 500 ms un petit fichier « relais » posé à côté
  de config.json.
- 2e lancement : le mutex existe déjà -> la 2e instance écrit sa
  demande (chemin du fichier du clic droit, ou rien) dans le relais et
  quitte ; la fenêtre existante passe au premier plan et joint le
  fichier demandé.

Hors Windows (dev) : pas de verrou (l'app démarre toujours), le relais
reste utilisable pour les tests.
"""
import json
import os
from pathlib import Path

MUTEX_NAME = "MistralDePoche_SingleInstance"
ERROR_ALREADY_EXISTS = 183
RELAY_FILENAME = "instance-relay.json"


def relay_path() -> Path:
    """Fichier relais : à côté de config.json (même exe, même dossier)."""
    # Import paresseux : aucune dépendance circulaire à la collecte des tests.
    from mistraldepoche.config import config_path

    return config_path().parent / RELAY_FILENAME


def acquire_instance_lock() -> tuple:
    """Posé au démarrage par la 1re instance. Retour (handle, erreur).

    handle = None et erreur = "already-running" : une autre instance
    vit déjà (le 2e lancement doit transmettre puis quitter). handle =
    None et autre erreur : le mutex n'a pas pu être posé ; l'app
    démarre quand même (comportement d'avant la mono-instance, tracé).
    Hors Windows : ("not-windows", "").
    """
    if os.name != "nt":
        return "not-windows", ""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [
        ctypes.c_void_p, wintypes.BOOL, ctypes.c_wchar_p,
    ]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = wintypes.BOOL
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if not handle:
        return None, f"CreateMutexW : erreur Windows {ctypes.get_last_error()}"
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(handle)
        return None, "already-running"
    return handle, ""


def release_instance_lock(handle) -> None:
    """Libère le verrou (tests). En production le handle vit jusqu'à la
    fin du process : Windows libère le mutex tout seul, pas de verrou
    fantôme après un crash."""
    if not handle or handle == "not-windows" or os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.CloseHandle(handle)


def forward_launch(file_path) -> tuple:
    """2e instance : enregistre sa demande pour la fenêtre existante.

    Retour (ok, erreur). file_path : chemin du fichier passé par le
    clic droit de l'Explorateur, ou None pour juste remettre la fenêtre
    au premier plan.
    """
    try:
        path = relay_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        # On repart d'un fichier neuf : un reste d'un lancement précédent
        # ne doit jamais être lu comme une nouvelle demande.
        try:
            path.unlink()
        except OSError:
            pass
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"file": file_path}, f, ensure_ascii=False)
        return True, ""
    except OSError as exc:
        return False, f"relais non écrit : {exc}"


def consume_relay() -> tuple:
    """1re instance : lit puis supprime la demande. (payload | None, erreur).

    payload = None : aucune demande en attente. En cas d'erreur, le
    fichier est quand même retiré pour ne pas rejouer le problème à
    chaque poll (sauf suppression impossible : la demande n'est alors
    pas traitée, elle ne doit pas être rejouée en boucle).
    """
    path = relay_path()
    if not path.is_file():
        return None, ""
    try:
        with open(path, encoding="utf-8") as f:
            raw = f.read()
    except OSError as exc:
        try:
            path.unlink()
        except OSError:
            pass
        return None, f"relais illisible : {exc}"
    try:
        path.unlink()
    except OSError as exc:
        return None, f"relais non supprimé : {exc}"
    try:
        payload = json.loads(raw)
    except ValueError:
        return None, "relais illisible : contenu JSON invalide"
    if not isinstance(payload, dict):
        return None, "relais illisible : contenu inattendu"
    return payload, ""


def clear_relay() -> None:
    """Au démarrage de la 1re instance : retire l'éventuel reste d'une
    demande reçue alors qu'aucune fenêtre ne vivait plus."""
    try:
        relay_path().unlink()
    except OSError:
        pass
