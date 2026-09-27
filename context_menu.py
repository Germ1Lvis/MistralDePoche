"""Installation / retrait de l'entrée « Discuter avec Mistral » du menu contextuel.

Usage :
    python context_menu.py install     (HKCU, pas besoin d'administrateur)
    python context_menu.py uninstall
    python context_menu.py test "texte pré-capturé"   (lance l'app sans toucher au registre)
"""

import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MENU_KEY = r"Software\Classes\*\shell\MistralDePoche"
COMMAND_KEY = MENU_KEY + r"\command"
MENU_LABEL = "Discuter avec Mistral"
ICON = r"shell32.dll,-15"

IS_WINDOWS = platform.system() == "Windows"


def _reg(operation: str, path: str, name: str = None, value: str = None, reg_type: str = None):
    cmd = ["reg", operation, path]
    if name is not None:
        cmd += ["/v", name]
    if reg_type:
        cmd += ["/t", reg_type]
    if value is not None:
        cmd += ["/d", value]
    cmd += ["/f"]
    subprocess.run(cmd, check=True)


def install() -> int:
    if not IS_WINDOWS:
        print("L'installation du menu contextuel n'est disponible que sous Windows.")
        return 1
    python = sys.executable
    entry = f'"{python}" "{ROOT / "main.py"}"'
    _reg("add", MENU_KEY, name=None, value=MENU_LABEL, reg_type="REG_SZ")
    _reg("add", MENU_KEY, name="Icon", value=ICON, reg_type="REG_SZ")
    _reg("add", COMMAND_KEY, value=entry, reg_type="REG_SZ")
    print(f"Entrée « {MENU_LABEL} » ajoutée au menu contextuel (clic droit sur sélection/fichiers).")
    print("Pour retirer : python context_menu.py uninstall")
    return 0


def uninstall() -> int:
    if not IS_WINDOWS:
        print("Disponible uniquement sous Windows.")
        return 1
    result = subprocess.run(["reg", "delete", MENU_KEY, "/f"], capture_output=True, text=True)
    if result.returncode == 0:
        print("Entrée retirée du menu contextuel.")
    else:
        print("Aucune entrée à retirer (ou déjà supprimée).")
    return 0


def test(selected_text: str) -> int:
    subprocess.run(
        [sys.executable, str(ROOT / "main.py"), "--text", selected_text],
        check=False,
    )
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in {"install", "uninstall", "test"}:
        print(__doc__)
        sys.exit(1)
    if sys.argv[1] == "install":
        sys.exit(install())
    if sys.argv[1] == "uninstall":
        sys.exit(uninstall())
    sys.exit(test(" ".join(sys.argv[2:])))
