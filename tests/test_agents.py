import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mistraldepoche import agents


def test_load_agents_finds_all_examples():
    loaded = agents.load_agents()
    assert {"mistral_base", "redaction_pro", "calcul_structure", "vulgarisation"} <= set(loaded)
    assert loaded["mistral_base"]["name"] == "Mistral Base"


def test_load_agent_missing_required_field(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"name": "Incomplet"}), encoding="utf-8")
    try:
        agents.load_agent(bad)
    except agents.AgentError as exc:
        assert "system_prompt" in str(exc)
    else:
        raise AssertionError("AgentError attendue")


def test_agent_model_per_backend():
    agent = {"model_cloud": "mistral-medium-latest", "model_local": "mistral:7b"}
    assert agents.agent_model(agent, "mistral") == "mistral-medium-latest"
    assert agents.agent_model(agent, "ollama") == "mistral:7b"


def test_agent_model_defaults():
    assert agents.agent_model({}, "ollama") == "mistral:7b"
    assert agents.agent_model({}, "mistral") == "mistral-small-latest"


def test_load_agents_empty_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(agents, "agents_dir", lambda: tmp_path)
    assert agents.load_agents() == {}
