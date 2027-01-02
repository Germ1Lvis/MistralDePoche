"""Chargement et sauvegarde de la configuration."""

import json
import os
import sys
from pathlib import Path

DEFAULT_CONFIG = {
    # E04 (décision du 30/12) : LOCAL est le backend par défaut au
    # lancement. Le mode "auto" (cloud dès qu'une clé est présente)
    # reste disponible dans les réglages / config.json.
    "backend": "ollama",
    "mistral_api_key_env": "MISTRAL_API_KEY",
    "mistral_base_url": "https://api.mistral.ai/v1",
    "ollama_base_url": "http://localhost:11434",
    "ollama_model_default": "gemma3:1b",
    "ollama_vision_model_default": "moondream",
    # S4 (ADR-9) : modèle du relais de traduction des réponses vision.
    # Dédié car le contexte d'une description d'image est petit : un gros
    # modèle de chat peut traduire sans coût RAM excessif (E11a).
    "ollama_translation_model_default": "gemma3:1b",
    # S5 (ADR-10) : réglages de réponse. system_prompt_custom vide = prompt
    # par défaut ; temperature None = valeur de l'API ; keep_alive Ollama
    # (le modèle reste chargé en RAM entre deux questions).
    "system_prompt_custom": "",
    "temperature": None,
    "keep_alive": "5m",
    "default_agent": "mistral_base",
    # S2 (V1.4, ADR-22) : filtre d'historique cloud. "cloud_only" =
    # double mémoire (défaut recommandé : le cloud ne voit que les
    # échanges faits en cloud) ; "full" = tout l'historique part au
    # cloud. Valeur inconnue -> cloud_only (fail-safe, voir
    # poc.cloud_history_mode).
    "cloud_history_mode": "cloud_only",
    # S4 (V1.4, ADR-25) : pseudonymisation déclarative v1 (tranche E09).
    # Switch OFF par défaut : elle ne sert que pour les questions
    # sensibles, jamais de surprise au premier envoi. terms = liste de
    # {"term": ..., "type": ...} (PERSONNE, PROJET, SOCIETE, AUTRE).
    # La table des codes est LOCALE et propre à chaque conversation :
    # elle n'est volontairement PAS dans la config.
    "pseudonymization_enabled": False,
    "pseudonymization_terms": [],
}

CONFIG_FILENAME = "config.json"
VALID_BACKENDS = {"auto", "mistral", "ollama"}


def project_root() -> Path:
    """Dossier de référence de la config (ADR-7, story S1).

    En exe (PyInstaller) : le dossier de l'exécutable, pour que
    config.json vive à côté de l'exe (esprit portable, E13a). Le dossier
    temporaire d'extraction _MEIxxxx ne convient pas : il change à chaque
    lancement, la config y était perdue et le modèle vision restait figé
    (découverte du 30/12).
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _directory_writable(directory: Path) -> bool:
    """Sonde d'écriture : le dossier accepte-t-il la création de fichiers."""
    try:
        probe = directory / ".mdp-write-probe"
        probe.write_text("", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def _fallback_root() -> Path:
    """Repli quand le dossier de l'exe n'est pas inscriptible (ex: Program
    Files) : %APPDATA%\\MistralDePoche, puis le dossier utilisateur."""
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "MistralDePoche"


def config_path() -> Path:
    """Chemin de config.json (ADR-7).

    Script : dossier du code. Exe : à côté de l'exécutable, repli
    %APPDATA%\\MistralDePoche si ce dossier n'est pas inscriptible
    (une config déjà présente à côté de l'exe reste utilisée : la lire
    ne demande pas d'écrire).
    """
    primary = project_root() / CONFIG_FILENAME
    if not getattr(sys, "frozen", False):
        return primary
    if primary.is_file() or _directory_writable(project_root()):
        return primary
    return _fallback_root() / CONFIG_FILENAME


def load_config() -> dict:
    config = dict(DEFAULT_CONFIG)
    path = config_path()
    if path.is_file():
        with open(path, encoding="utf-8") as f:
            user_values = json.load(f)
        if not isinstance(user_values, dict):
            raise ValueError(f"{path} doit contenir un objet JSON")
        config.update(user_values)
    return config


def save_config(config: dict) -> None:
    merged = load_config()
    merged.update(config)
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # S4 + retour terrain 31/12 : un fichier caché ne peut pas être
    # réouvert en "w" sous Windows (CREATE_ALWAYS refuse un fichier
    # caché) : retirer l'attribut caché avant d'écrire, le reposer après.
    set_writable(path)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=2, ensure_ascii=False)
    # S4 (V1.3) : config.json ne doit pas encombrer le dossier de l'exe.
    set_hidden(path)


FILE_ATTRIBUTE_HIDDEN = 0x2
INVALID_FILE_ATTRIBUTES = 0xFFFFFFFF


def _windows_file_attributes(path) -> int:
    """Attributs actuels d'un fichier Windows, ou INVALID_FILE_ATTRIBUTES.
    Prototypes posés explicitement (convention du projet)."""
    import ctypes

    GetFileAttributesW = ctypes.windll.kernel32.GetFileAttributesW
    GetFileAttributesW.argtypes = [ctypes.c_wchar_p]
    GetFileAttributesW.restype = ctypes.c_uint32
    return GetFileAttributesW(str(path))


def set_hidden(path) -> bool:
    """S4 (V1.3, décision Germain 31/12) : pose l'attribut caché Windows
    (FILE_ATTRIBUTE_HIDDEN) sur un fichier : config.json et les logs
    ne doivent pas encombrer le dossier de l'exe dans l'Explorateur.
    Les attributs existants sont conservés (OR, pas de remplacement :
    SetFileAttributesW écrase tout le jeu d'attributs). Silencieux hors
    Windows ou en cas d'échec : cacher est un confort, jamais une cause
    d'erreur. Prototypes posés explicitement (BOOL = c_int, DWORD = c_uint32)."""
    if os.name != "nt":
        return False
    try:
        import ctypes

        SetFileAttributesW = ctypes.windll.kernel32.SetFileAttributesW
        SetFileAttributesW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32]
        SetFileAttributesW.restype = ctypes.c_int
        attrs = _windows_file_attributes(path)
        if attrs == INVALID_FILE_ATTRIBUTES:
            target = FILE_ATTRIBUTE_HIDDEN
        else:
            target = attrs | FILE_ATTRIBUTE_HIDDEN
        return bool(SetFileAttributesW(str(path), target))
    except Exception:
        return False


def set_writable(path) -> bool:
    """S4 (V1.3, retour terrain 31/12) : retire l'attribut caché posé par
    set_hidden. Sous Windows, ouvrir en écriture avec troncature (mode
    "w" de Python, CREATE_ALWAYS) un fichier CACHÉ échoue avec
    Permission denied : config.json devenait insauvegardable dès le
    2e enregistrement (le 1er pose l'attribut caché). Seul l'attribut
    caché est retiré : un fichier readonly posé volontairement par
    l'utilisateur doit continuer d'échouer. Silencieux hors Windows."""
    if os.name != "nt":
        return False
    try:
        attrs = _windows_file_attributes(path)
        if attrs == INVALID_FILE_ATTRIBUTES or not attrs & FILE_ATTRIBUTE_HIDDEN:
            return True  # rien à faire (fichier absent : sa création est libre)
        import ctypes

        SetFileAttributesW = ctypes.windll.kernel32.SetFileAttributesW
        SetFileAttributesW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32]
        SetFileAttributesW.restype = ctypes.c_int
        return bool(SetFileAttributesW(str(path), attrs & ~FILE_ATTRIBUTE_HIDDEN))
    except Exception:
        return False


def resolve_backend(config: dict) -> str:
    """Détermine le backend effectif selon 'backend' et la clé API disponible."""
    mode = config.get("backend", "auto")
    if mode not in VALID_BACKENDS:
        raise ValueError(f"Backend inconnu : {mode!r} (valides : {sorted(VALID_BACKENDS)})")
    if mode == "auto":
        env_name = config.get("mistral_api_key_env", "MISTRAL_API_KEY")
        return "mistral" if os.environ.get(env_name) else "ollama"
    return mode


def mistral_api_key(config: dict) -> str:
    env_name = config.get("mistral_api_key_env", "MISTRAL_API_KEY")
    return os.environ.get(env_name, "")
