import ctypes
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mistraldepoche import system_info


def test_memorystatusex_fields_are_64bit():
    """Règle du lot 1 : les vraies adresses/valeurs 64 bits exigent des
    champs déclarés (DWORDLONG = c_ulonglong), sinon ctypes tronque."""
    fields = dict(system_info.MEMORYSTATUSEX._fields_)
    assert fields["dwLength"] is ctypes.c_ulong, "dwLength = DWORD"
    assert fields["ullTotalPhys"] is ctypes.c_ulonglong, (
        "ullTotalPhys est un DWORDLONG : c_ulonglong, pas un 32 bits tronqué"
    )
    assert fields["ullAvailPhys"] is ctypes.c_ulonglong
    offset_total = system_info.MEMORYSTATUSEX.ullTotalPhys.offset
    assert offset_total >= 8, "les deux DWORD (8 octets) précèdent les DWORDLONG"


def test_total_ram_off_windows_returns_none(monkeypatch):
    """Hors Windows : pas de ctypes.windll, la fonction rend None au lieu
    de planter (le panneau affiche « RAM totale : inconnue »)."""
    monkeypatch.setattr(system_info, "IS_WINDOWS", False)
    assert system_info.total_ram_gb() is None


def test_ram_profile_thresholds():
    """Profil 4/8/16 Go (ADR-9) : seuils 6 et 14 Go, None = inconnu."""
    assert system_info.ram_profile(None) == "inconnu"
    assert system_info.ram_profile(3.5) == "4"
    assert system_info.ram_profile(6.0) == "8"
    assert system_info.ram_profile(8.0) == "8"
    assert system_info.ram_profile(13.9) == "8"
    assert system_info.ram_profile(14.0) == "16"
    assert system_info.ram_profile(32.0) == "16"


def test_recommendations_match_existing_docs():
    """Les recommandations restent alignées sur le README/EXIGENCES :
    gemma3:1b pour les machines modestes, mistral:7b et gemma3:4b en
    option 16 Go (E11a)."""
    for profile in ("4", "8"):
        assert "gemma3:1b" in system_info.recommendations_text(profile)
    big = system_info.recommendations_text("16")
    assert "mistral:7b" in big, "16 Go : le chat peut monter en mistral:7b"
    assert "gemma3:4b" in big, "E11a : modèle vision optionnel 16 Go et plus"


def test_recommendations_unknown_profile_has_fallback():
    """Profil inconnu : le panneau invite à cliquer 4/8/16 au lieu de montrer
    une zone vide."""
    text = system_info.recommendations_text("inconnu")
    assert text and "4 Go" in text and "16 Go" in text
