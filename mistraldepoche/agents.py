"""Chargement des agents depuis le dossier agents/."""

import json
from pathlib import Path

from .config import project_root

REQUIRED_FIELDS = ("name", "system_prompt")
AGENTS_DIRNAME = "agents"


def agents_dir() -> Path:
    return project_root() / AGENTS_DIRNAME


class AgentError(ValueError):
    pass


def load_agent(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        agent = json.load(f)
    if not isinstance(agent, dict):
        raise AgentError(f"{path.name} doit contenir un objet JSON")
    for field in REQUIRED_FIELDS:
        if not agent.get(field):
            raise AgentError(f"{path.name} : champ obligatoire manquant '{field}'")
    return agent


def load_agents() -> dict:
    """Retourne {id: agent} pour chaque fichier JSON du dossier agents/."""
    directory = agents_dir()
    agents: dict[str, dict] = {}
    if not directory.is_dir():
        return agents
    for path in sorted(directory.glob("*.json")):
        agent = load_agent(path)
        agents[path.stem] = agent
    return agents


def agent_model(agent: dict, backend: str) -> str:
    """Modèle à utiliser pour un agent selon le backend."""
    if backend == "ollama":
        return agent.get("model_local") or "mistral:7b"
    return agent.get("model_cloud") or "mistral-small-latest"
