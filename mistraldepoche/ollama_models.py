"""Liste des modèles Ollama installés via GET /api/tags (ADR-9, story S3).

L'API officielle d'Ollama, zéro dépendance : tout reste local. Un timeout
court pour ne pas bloquer l'interface si le serveur est absent.
"""

import requests

DEFAULT_TIMEOUT = 2.0


def fetch_installed_models(config: dict, timeout: float = DEFAULT_TIMEOUT):
    """Modèles installés dans le serveur Ollama de la config.

    Retourne ([{"name": str, "size_gb": float}], ""). En cas d'erreur :
    ([], message) : le panneau affiche le message sans planter.
    """
    base = config.get("ollama_base_url", "http://localhost:11434").rstrip("/")
    try:
        response = requests.get(f"{base}/api/tags", timeout=timeout)
        if response.status_code != 200:
            return [], f"Ollama a répondu avec le code {response.status_code} ({base})."
        models = []
        for item in response.json().get("models") or []:
            name = item.get("name", "")
            if not name:
                continue
            size = item.get("size") or 0
            models.append({"name": name, "size_gb": round(size / (1024 ** 3), 1)})
        models.sort(key=lambda m: m["name"])
        return models, ""
    except (requests.RequestException, ValueError) as exc:
        return [], f"Ollama indisponible ({base}) : {exc}"
