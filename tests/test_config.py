import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mistraldepoche import config


def test_default_config_when_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "project_root", lambda: tmp_path)
    assert config.load_config() == config.DEFAULT_CONFIG


def test_load_existing_config(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "project_root", lambda: tmp_path)
    (tmp_path / "config.json").write_text(
        json.dumps({"backend": "ollama", "ollama_model_default": "mixtral:8x7b"}),
        encoding="utf-8",
    )
    cfg = config.load_config()
    assert cfg["backend"] == "ollama"
    assert cfg["ollama_model_default"] == "mixtral:8x7b"
    assert cfg["mistral_base_url"] == config.DEFAULT_CONFIG["mistral_base_url"]


def test_save_config_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "project_root", lambda: tmp_path)
    config.save_config({"backend": "mistral"})
    saved = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    assert saved["backend"] == "mistral"


def test_resolve_backend_auto_with_key(monkeypatch):
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    assert config.resolve_backend({"backend": "auto"}) == "mistral"


def test_resolve_backend_auto_without_key(monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    assert config.resolve_backend({"backend": "auto"}) == "ollama"


def test_resolve_backend_forced():
    assert config.resolve_backend({"backend": "mistral"}) == "mistral"
    assert config.resolve_backend({"backend": "ollama"}) == "ollama"


def test_resolve_backend_invalid():
    try:
        config.resolve_backend({"backend": "nonsense"})
    except ValueError as exc:
        assert "Backend inconnu" in str(exc)
    else:
        raise AssertionError("ValueError attendue")


def test_config_next_to_exe_when_frozen(tmp_path, monkeypatch):
    """S1 (ADR-7) : en exe, config.json vit a cote de l'executable,
    pas dans le dossier temporaire PyInstaller (qui change a chaque
    lancement : la config y etait perdue, modele vision fige)."""
    exe = tmp_path / "MistralDePoche.exe"
    exe.write_text("fake", encoding="utf-8")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    assert config.project_root() == tmp_path
    assert config.config_path() == tmp_path / "config.json"


def test_config_falls_back_to_appdata_when_exe_dir_readonly(tmp_path, monkeypatch):
    """S1 (ADR-7) : dossier de l'exe non inscriptible ( ex: Program
    Files ) -> repli %APPDATA%\\MistralDePoche."""
    exe = tmp_path / "prog" / "MistralDePoche.exe"
    exe.parent.mkdir()
    exe.write_text("fake", encoding="utf-8")
    appdata = tmp_path / "appdata"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setattr(config, "_directory_writable", lambda d: False)
    assert config.config_path() == appdata / "MistralDePoche" / "config.json"


def test_existing_config_next_to_exe_is_used_even_if_readonly_dir(tmp_path, monkeypatch):
    """S1 : une config deja presente a cote de l'exe reste UTILISEE :
    la lire ne demande pas d'ecrire (repli seulement si absente et
    dossier non inscriptible)."""
    exe = tmp_path / "MistralDePoche.exe"
    exe.write_text("fake", encoding="utf-8")
    (tmp_path / "config.json").write_text(json.dumps({"backend": "mistral"}), encoding="utf-8")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    monkeypatch.setattr(config, "_directory_writable", lambda d: False)
    assert config.config_path() == tmp_path / "config.json"
    assert config.load_config()["backend"] == "mistral"


def test_save_config_roundtrip_next_to_exe(tmp_path, monkeypatch):
    """S1 : ecriture puis relecture au meme endroit, a cote de l'exe."""
    exe = tmp_path / "MistralDePoche.exe"
    exe.write_text("fake", encoding="utf-8")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    config.save_config({"backend": "mistral"})
    assert (tmp_path / "config.json").is_file()
    cfg = config.load_config()
    assert cfg["backend"] == "mistral"
    assert cfg["ollama_model_default"] == config.DEFAULT_CONFIG["ollama_model_default"]


def test_directory_writable_probe(tmp_path, monkeypatch):
    """S1 : la sonde d'ecriture detecte un dossier inscriptible."""
    assert config._directory_writable(tmp_path) is True

    def fail(self, data, encoding=None):
        raise OSError("lecture seule")

    monkeypatch.setattr(Path, "write_text", fail)
    assert config._directory_writable(tmp_path) is False


# --- V1.3 S4 (décision Germain 31/12) : fichiers cachés Windows ---

def test_set_hidden_behaves_per_platform(tmp_path):
    """S4 : set_hidden ne lève jamais et ne corrompt pas le fichier.
    Le comportement attendu dépend de l'OS du runner : harnais local
    (Linux) = ne fait rien (False) ; CI windows-latest = l'attribut
    caché se pose réellement (True). Incident run CI #69/#70 : ce test
    affirmait False en dur, vrai seulement hors Windows."""
    import os

    target = tmp_path / "config.json"
    target.write_text("{}", encoding="utf-8")
    result = config.set_hidden(target)
    if os.name == "nt":
        assert result is True, "sur Windows l'attribut caché doit être posé"
    else:
        assert result is False, "hors Windows : pas d'attribut, pas d'erreur"
    assert target.read_text(encoding="utf-8") == "{}", "le fichier est intact"


def test_set_hidden_prototypes_are_explicit():
    """S4 : prototypes ctypes posés explicitement (convention du projet,
    SetFileAttributesW : BOOL = c_int, DWORD = c_uint32)."""
    import inspect

    source = inspect.getsource(config.set_hidden)
    assert "os.name != \"nt\"" in source, "garde Windows explicite"
    assert "SetFileAttributesW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32]" in source
    assert "SetFileAttributesW.restype = ctypes.c_int" in source
    assert "FILE_ATTRIBUTE_HIDDEN = 0x2" in source
    assert "except Exception" in source, "un échec de cache n'est jamais une erreur"


def test_save_config_hides_config_file(tmp_path, monkeypatch):
    """S4 : chaque écriture de config.json pose l'attribut caché."""
    import inspect

    source = inspect.getsource(config.save_config)
    assert "set_hidden(path)" in source, "config.json devient caché à l'écriture"
