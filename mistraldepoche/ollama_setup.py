"""Installation assistée d'Ollama (Windows), toujours proposée avec validation explicite.

Rien n'est téléchargé ni installé sans un clic explicite de l'utilisateur : le
POC affiche un bouton quand Ollama est absent, puis demande une validation
avant chaque étape (installateur, modèle).
"""

import os
import shutil
import subprocess
from pathlib import Path

INSTALLER_URL = "https://ollama.com/download/OllamaSetup.exe"
SILENT_FLAGS = ["/SILENT"]
# Modèle par défaut choisi pour les PC modests (8 Go de RAM, navigateur ouvert) :
# gemma3:1b = environ 0,8 Go sur disque, environ 1,5 Go en RAM, bon en français.
MODEL_DEFAULT = "gemma3:1b"
MODEL_SIZE_HINTS = {
    "gemma3:1b": "environ 0,8 Go (environ 1,5 Go en RAM)",
    "gemma3:270m": "environ 0,3 Go",
    "llama3.2:1b": "environ 1,3 Go",
    "llama3.2:3b": "environ 2 Go",
    "qwen2.5:1.5b": "environ 1 Go",
    "mistral:7b": "environ 4,5 Go (16 Go de RAM recommandés)",
    "moondream": "environ 1,7 Go (environ 2,5 Go en RAM ; modèle vision, images)",
}


def model_size_hint(model: str) -> str:
    """Taille lisible d'un modèle pour l'affichage (téléchargement)."""
    return MODEL_SIZE_HINTS.get(model, "taille variable selon le modèle")


def ollama_executable() -> str:
    """Chemin de ollama.exe s'il est installé ('' sinon)."""
    found = shutil.which("ollama")
    if found:
        return found
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe",
        Path("C:/Program Files/Ollama/ollama.exe"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return ""


def is_installed() -> bool:
    return bool(ollama_executable())


def build_install_command(installer_path: str) -> list:
    """Commande d'installation silencieuse de l'installateur Ollama."""
    return [installer_path] + list(SILENT_FLAGS)


def build_pull_command(model: str = MODEL_DEFAULT) -> list:
    """Commande de téléchargement du modèle via ollama pull."""
    exe = ollama_executable()
    if not exe:
        raise RuntimeError("ollama.exe introuvable : installez Ollama d'abord")
    return [exe, "pull", model]


def build_rm_command(model: str) -> list:
    """Commande de suppression d'un modèle téléchargé (ollama rm)."""
    exe = ollama_executable()
    if not exe:
        raise RuntimeError("ollama.exe introuvable : installez Ollama d'abord")
    return [exe, "rm", model]


def build_serve_command() -> list:
    """Commande pour lancer le serveur Ollama (repli si non démarré par l'installeur)."""
    exe = ollama_executable()
    if not exe:
        raise RuntimeError("ollama.exe introuvable : installez Ollama d'abord")
    return [exe, "serve"]


def run_installer(installer_path: str) -> bool:
    """Lance l'installation silencieuse ; True si l'installateur sort sans erreur."""
    # Retour terrain 31/12 (freeze setx) : les commandes Windows sortent en
    # code page OEM (cp850), que le décodage texte cp1252 refuse sur les
    # accents → UnicodeDecodeError dans le thread de lecture. errors=
    # "replace" suffit : seul le code retour compte.
    proc = subprocess.run(
        build_install_command(installer_path),
        capture_output=True, text=True, errors="replace",
    )
    return proc.returncode == 0


def pull_model(model: str = MODEL_DEFAULT) -> bool:
    """Télécharge le modèle ; True si ollama pull sort sans erreur."""
    proc = subprocess.run(
        build_pull_command(model),
        capture_output=True,
        text=True,
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return proc.returncode == 0


def rm_model(model: str) -> bool:
    """Supprime le modèle du disque ; True si ollama rm sort sans erreur."""
    proc = subprocess.run(
        build_rm_command(model),
        capture_output=True,
        text=True,
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return proc.returncode == 0
