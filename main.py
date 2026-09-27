"""Point d'entrée : python main.py [--text "..." | --context word]"""

import argparse
import sys


def main() -> int:
    parser = argparse.ArgumentParser(
        description="MistralDePoche : discute avec Mistral du texte sélectionné."
    )
    parser.add_argument(
        "--text", default=None,
        help="Texte sélectionné à passer en contexte (sinon capture via le presse-papier).",
    )
    parser.add_argument(
        "--context", default=None,
        help="Contexte applicatif : word, powerpoint, excel, browser, catia, hypermesh, mail, other.",
    )
    parser.add_argument(
        "--no-capture", action="store_true",
        help="Ne pas tenter de capturer la sélection (fenêtre de chat simple).",
    )
    args = parser.parse_args()

    from mistraldepoche.app import run, run_with_capture

    if args.text is not None:
        run(selected_text=args.text, app_context=args.context or "other")
        return 0
    if args.no_capture:
        run(selected_text="", app_context=args.context or "other")
        return 0
    run_with_capture()
    return 0


if __name__ == "__main__":
    sys.exit(main())
