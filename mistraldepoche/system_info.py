"""Profil machine pour les recommandations de modèles (ADR-9, story S3).

La RAM TOTALE (pas la RAM libre) détermine ce qu'une machine peut faire
tourner : c'est le profil 4 / 8 / 16 Go affiché dans le panneau Modèles.
Lecture via GlobalMemoryStatusEx, prototypes posés explicitement (règle du
lot 1 : sans déclaration, ctypes passe des pointeurs 32 bits et tronque
les DWORDLONG 64 bits).
"""

import ctypes
import platform

IS_WINDOWS = platform.system() == "Windows"


class MEMORYSTATUSEX(ctypes.Structure):
    """Structure officielle de GlobalMemoryStatusEx (champs DWORDLONG = 64 bits)."""

    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def total_ram_gb():
    """RAM totale en Go (float), ou None si indisponible.

    Hors Windows ou échec de l'appel : None (le panneau affiche alors
    « RAM totale : inconnue » et le profil reste surchargeable à la main).
    """
    if not IS_WINDOWS:
        return None
    kernel32 = ctypes.windll.kernel32
    kernel32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(MEMORYSTATUSEX)]
    kernel32.GlobalMemoryStatusEx.restype = ctypes.c_int
    stat = MEMORYSTATUSEX()
    stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    if not kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
        return None
    return stat.ullTotalPhys / (1024 ** 3)


def ram_profile(ram_gb):
    """Profil matériel en trois classes : « 4 », « 8 », « 16 » (Go), ou
    « inconnu » si la RAM n'a pas pu être lue. Le profil est surchargeable
    dans le panneau (ADR-9)."""
    if ram_gb is None:
        return "inconnu"
    if ram_gb < 6:
        return "4"
    if ram_gb < 14:
        return "8"
    return "16"


RECOMMENDATIONS = {
    "4": (
        "Machine modeste (profil 4 Go) :\n"
        "- Chat : gemma3:1b (environ 0,8 Go, environ 1,5 Go en RAM), fermez "
        "les autres applications\n"
        "- Vision : moondream possible mais serré (environ 2,5 Go en RAM)\n"
        "- mistral:7b déconseillé (16 Go de RAM recommandés)"
    ),
    "8": (
        "Machine standard (profil 8 Go) :\n"
        "- Chat : gemma3:1b par défaut (environ 1,5 Go en RAM)\n"
        "- Vision : moondream (environ 2,5 Go en RAM)\n"
        "- mistral:7b possible en fermant le navigateur (environ 8 Go en RAM)"
    ),
    "16": (
        "Machine confortable (profil 16 Go et plus) :\n"
        "- Chat : mistral:7b pour une meilleure qualité (environ 4,5 Go)\n"
        "- Vision : gemma3:4b en option (E11a) ou moondream\n"
        "- La traduction des réponses vision peut passer par un modèle plus gros"
    ),
}


def recommendations_text(profile: str) -> str:
    """Recommandations lisibles pour un profil donné (4/8/16)."""
    return RECOMMENDATIONS.get(
        profile,
        "Profil inconnu : cliquez 4 Go / 8 Go / 16 Go pour afficher "
        "les recommandations correspondantes.",
    )
