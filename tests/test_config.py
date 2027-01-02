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
    assert config.FILE_ATTRIBUTE_HIDDEN == 0x2, (
        "la constante caché vit au niveau module (partagée par "
        "set_hidden et set_writable, retour terrain 31/12)"
    )
    assert config.INVALID_FILE_ATTRIBUTES == 0xFFFFFFFF, "sentinelle d'échec"
    assert "except Exception" in source, "un échec de cache n'est jamais une erreur"


def test_save_config_hides_config_file(tmp_path, monkeypatch):
    """S4 : chaque écriture de config.json pose l'attribut caché."""
    import inspect

    source = inspect.getsource(config.save_config)
    assert "set_hidden(path)" in source, "config.json devient caché à l'écriture"


def test_save_config_unhides_before_writing():
    """Retour terrain V1.3 : sous Windows, ouvrir en mode \"w\" (CREATE_ALWAYS)
    un fichier CACHÉ échoue avec Permission denied. S4 cache config.json
    dès la 1re sauvegarde : la 2e devenait impossible (Errno 13 de
    Germain). save_config doit retirer l'attribut caché AVANT l'écriture
    (set_writable), puis le reposer après."""
    import inspect

    source = inspect.getsource(config.save_config)
    assert "set_writable(path)" in source, (
        "l'attribut caché est retiré avant l'écriture"
    )
    assert source.index("set_writable(path)") < source.index('open(path, "w"'), (
        "set_writable est appelé AVANT le open en mode w"
    )
    assert source.index("set_writable(path)") < source.index("set_hidden(path)"), (
        "l'ordre est : retirer caché, écrire, reposer caché"
    )


def test_hidden_config_survives_second_save(tmp_path, monkeypatch):
    """Non-régression du bug terrain : deux sauvegardes successives doivent
    réussir alors que la 1re a posé l'attribut caché. Sur CI Windows, ce
    test reproduit exactement l'Errno 13 si set_writable manque ; sur le
    harnais Linux, il vérifie au moins que rien ne casse."""
    monkeypatch.setattr(config, "project_root", lambda: tmp_path)
    config.save_config({"backend": "ollama"})
    config.save_config({"mistral_model": "mistral-small-latest"})
    reloaded = config.load_config()
    assert reloaded.get("backend") == "ollama", "la 1re valeur survit au 2e save"
    assert reloaded.get("mistral_model") == "mistral-small-latest", (
        "la 2e sauvegarde a réussi malgré l'attribut caché"
    )


def test_set_hidden_preserves_other_attributes():
    """S4 : SetFileAttributesW REMPLACE tout le jeu d'attributs : set_hidden
    doit faire un OR avec les attributs existants pour ne pas perdre
    readonly (pose volontairement par l'utilisateur) ni archive."""
    import inspect

    source = inspect.getsource(config.set_hidden)
    assert "attrs | FILE_ATTRIBUTE_HIDDEN" in source, (
        "l'attribut caché est ajouté aux attributs existants (OR)"
    )


def test_set_writable_only_removes_hidden():
    """Retour terrain V1.3 : set_writable ne retire QUE l'attribut caché.
    Un fichier readonly posé volontairement doit continuer d'échouer :
    seul le bit caché disparaît (AND NOT)."""
    import inspect

    source = inspect.getsource(config.set_writable)
    assert "attrs & ~FILE_ATTRIBUTE_HIDDEN" in source, (
        "seul l'attribut caché est retiré, pas les autres"
    )


def test_set_writable_behaves_per_platform(tmp_path):
    """set_writable ne lève jamais et ne corrompt pas le fichier, quel que
    soit l'OS du runner (harnais Linux = no-op, CI Windows = réel)."""
    import os

    target = tmp_path / "config.json"
    target.write_text("{}", encoding="utf-8")
    result = config.set_writable(target)
    assert result in (True, False), "jamais d'exception, jamais d'autre valeur"
    assert target.read_text(encoding="utf-8") == "{}", "le fichier est intact"


def test_default_config_cloud_history_mode():
    """S2 (V1.4, ADR-22) : défaut = double mémoire (le cloud ne voit
    que les échanges faits en cloud)."""
    assert config.DEFAULT_CONFIG["cloud_history_mode"] == "cloud_only"


def test_default_config_pseudonymization_s4():
    """S4 (V1.4, ADR-25) : la pseudonymisation est OFF par défaut
    (aucune surprise au premier envoi) et la liste de termes déclarés
    démarre vide. La table des codes n'est volontairement PAS dans la
    config : elle est locale et propre à chaque conversation."""
    assert config.DEFAULT_CONFIG["pseudonymization_enabled"] is False
    assert config.DEFAULT_CONFIG["pseudonymization_terms"] == []
    assert "pseudonymization_table" not in config.DEFAULT_CONFIG, (
        "la table de pseudonymes ne doit jamais être persistée"
    )
