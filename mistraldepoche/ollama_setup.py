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
MODEL_DEFAULT = "mistral:7b"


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


def build_serve_command() -> list:
    """Commande pour lancer le serveur Ollama (repli si non démarré par l'installeur)."""
    exe = ollama_executable()
    if not exe:
        raise RuntimeError("ollama.exe introuvable : installez Ollama d'abord")
    return [exe, "serve"]


def run_installer(installer_path: str) -> bool:
    """Lance l'installation silencieuse ; True si l'installateur sort sans erreur."""
    proc = subprocess.run(build_install_command(installer_path), capture_output=True, text=True)
    return proc.returncode == 0


def pull_model(model: str = MODEL_DEFAULT) -> bool:
    """Télécharge le modèle ; True si ollama pull sort sans erreur."""
    proc = subprocess.run(
        build_pull_command(model),
        capture_output=True,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return proc.returncode == 0
