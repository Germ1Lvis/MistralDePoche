"""Constantes du menu contextuel Windows « Discuter avec Mistral ».

Installation : MistralDePoche.exe --install-menu (HKCU, pas besoin
d'administrateur). L'exe inscrit sa propre commande (voir
poc.expected_menu_command), ce module ne fournit que les clés registre
et le libellé, partagés entre l'installation et la vérification.

Retrait de l'entrée :
    reg delete HKCU\\Software\\Classes\\*\\shell\\MistralDePoche /f
"""

MENU_KEY = r"Software\\Classes\\*\\shell\\MistralDePoche"
COMMAND_KEY = MENU_KEY + r"\\command"
MENU_LABEL = "Discuter avec Mistral"
