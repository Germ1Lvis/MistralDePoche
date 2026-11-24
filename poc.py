"""POC exécutable MistralDePoche : micro-fonctions de base uniquement.

- capture de la sélection (Ctrl+C simulé sur Windows, presse-papier restauré),
  avec repli sur le contenu actuel du presse-papier
- fenêtre de chat Tkinter toujours au-dessus, avec ligne d'état au démarrage
  (backend effectif, clé API / Ollama détecté, entrée de menu contextuel)
- streaming vers l'API Mistral (MISTRAL_API_KEY) ou Ollama local en repli ;
  toute erreur (réseau comprise) est affichée dans la discussion
- bouton « Copier la réponse »

Hors périmètre POC (à ajuster plus tard) : choix d'agent, prompts contextuels
par application, injection dans la sélection.

Usage : MistralDePoche-POC.exe [--text "..."] [--no-capture] [--install-menu]
"""

import argparse
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, scrolledtext

import requests

from context_menu import COMMAND_KEY, MENU_KEY, MENU_LABEL
from mistraldepoche.backends import chat
from mistraldepoche.capture import IS_WINDOWS, clipboard_text, context_prompt, get_selected_text
from mistraldepoche.config import load_config, mistral_api_key, resolve_backend

SYSTEM_PROMPT = (
    "Tu es Mistral, un assistant utile, direct et bienveillant. "
    "Réponds en français par défaut, sauf si l'utilisateur écrit dans une autre langue."
)

MODEL_CLOUD = "mistral-small-latest"

BG = "#f4f0fa"
ACCENT = "#fb5607"
BG_DARK = "#e6e0ef"


def poc_model(config: dict, backend: str) -> str:
    """Modèle utilisé par le POC selon le backend effectif."""
    if backend == "ollama":
        return config.get("ollama_model_default", "mistral:7b")
    return MODEL_CLOUD


def build_messages(selected_text: str, history: list, user_text: str) -> list:
    """Construit la liste de messages envoyée au backend."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    if selected_text:
        messages.append({
            "role": "system",
            "content": (
                "Texte sélectionné par l'utilisateur (contexte) :\n"
                f'"""\n{selected_text}\n"""'
            ),
        })
    messages.extend(history)
    messages.append({"role": "user", "content": user_text})
    return messages


def backend_hint(backend: str, config: dict, reachable: bool = True) -> str:
    """Aide affichée quand aucune source Mistral n'est utilisable."""
    if backend == "mistral":
        if not mistral_api_key(config):
            return "Aucune clé API : définissez la variable d'environnement MISTRAL_API_KEY."
        return ""
    if not reachable:
        return (
            "Ollama indisponible : lancez Ollama (ollama pull mistral:7b) "
            "ou définissez MISTRAL_API_KEY."
        )
    return ""


def expected_menu_command() -> str:
    """Commande attendue dans le registre pour le menu contextuel."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    return f'"{sys.executable}" "{Path(__file__).resolve()}"'


def installed_menu_command() -> str:
    """Commande enregistrée dans HKCU pour le menu contextuel ('' si absent)."""
    if not IS_WINDOWS:
        return ""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, COMMAND_KEY) as key:
            return winreg.QueryValueEx(key, "")[0]
    except OSError:
        return ""


def install_context_menu() -> int:
    """Installe l'entrée « Discuter avec Mistral » (HKCU, sans admin) vers cet exécutable."""
    if not IS_WINDOWS:
        print("Installation du menu contextuel : réservé à Windows.")
        return 1
    import winreg

    command = expected_menu_command()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, MENU_KEY) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, MENU_LABEL)
        winreg.SetValueEx(key, "Icon", 0, winreg.REG_SZ, r"shell32.dll,-15")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, COMMAND_KEY) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, command)
    print(f"Entrée « {MENU_LABEL} » installée : {command}")
    return 0


class ChatPoc(tk.Tk):
    """Fenêtre de chat minimale : contexte, discussion, copier la réponse."""

    def __init__(self, selected_text: str = ""):
        super().__init__()
        self.withdraw()
        self.selected_text = selected_text
        self.config = load_config()
        self.backend = resolve_backend(self.config)
        self.history: list = []
        self._build_ui()
        self._center_and_show()
        threading.Thread(target=self._status_check, daemon=True).start()

    def _build_ui(self):
        self.title("MistralDePoche — POC")
        self.configure(bg=BG)
        self.attributes("-topmost", True)

        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=12, pady=(10, 6))
        backend_label = {
            "mistral": "☁️ API Mistral",
            "ollama": "🖥️ Ollama (local)",
        }.get(self.backend, self.backend)
        tk.Label(top, text=backend_label, bg=BG, fg="#666").pack(side="right")
        if IS_WINDOWS:
            tk.Button(
                top, text="Installer dans le menu contextuel",
                command=self._install_menu, relief="groove", cursor="hand2",
            ).pack(side="left")

        if self.selected_text:
            ctx_frame = tk.LabelFrame(self, text="Texte sélectionné", bg=BG, fg="#555")
            ctx_frame.pack(fill="x", padx=12, pady=4)
            ctx_text = scrolledtext.ScrolledText(ctx_frame, height=5, wrap="word", relief="flat")
            ctx_text.insert("1.0", self.selected_text)
            ctx_text.configure(state="disabled", bg=BG_DARK)
            ctx_text.pack(fill="x", padx=6, pady=4)

        chat_frame = tk.Frame(self, bg=BG)
        chat_frame.pack(fill="both", expand=True, padx=12, pady=4)
        self.conversation = scrolledtext.ScrolledText(
            chat_frame, wrap="word", state="disabled", relief="flat", bg="white"
        )
        self.conversation.pack(fill="both", expand=True)
        self.conversation.tag_configure("user", foreground="#7b2d8b", justify="right")
        self.conversation.tag_configure("assistant", foreground="#222")
        self.conversation.tag_configure("error", foreground="#c0392b")
        self.conversation.tag_configure("meta", foreground="#999")

        bottom = tk.Frame(self, bg=BG)
        bottom.pack(fill="x", padx=12, pady=(2, 10))
        self.entry = tk.Text(bottom, height=3, wrap="word", relief="solid", borderwidth=1)
        self.entry.pack(side="left", fill="both", expand=True)
        self.entry.bind("<Return>", self._on_enter)
        send_btn = tk.Button(
            bottom, text="Envoyer", command=self._send, bg=ACCENT, fg="white",
            relief="flat", padx=14, cursor="hand2",
        )
        send_btn.pack(side="left", padx=(8, 0), fill="y")
        copy_btn = tk.Button(
            bottom, text="Copier la réponse", command=self._copy_last_reply,
            relief="groove", cursor="hand2",
        )
        copy_btn.pack(side="left", padx=(8, 0), fill="y")
        if self.selected_text:
            self.entry.insert("1.0", context_prompt("other"))
            self.entry.focus_set()

    def _center_and_show(self):
        self.update_idletasks()
        width, height = 560, 560
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{width}x{height}+{(sw - width) // 2}+{(sh - height) // 3}")
        self.deiconify()

    def _status_check(self):
        lines = []
        reachable = True
        if self.backend == "mistral":
            key = mistral_api_key(self.config)
            state = "clé trouvée" if key else "clé ABSENTE (variable MISTRAL_API_KEY)"
            lines.append(f"Backend : API Mistral — {state}.")
        else:
            base = self.config.get("ollama_base_url", "http://localhost:11434").rstrip("/")
            try:
                reachable = requests.get(f"{base}/api/tags", timeout=2).status_code == 200
            except requests.RequestException:
                reachable = False
            lines.append(
                f"Backend : Ollama local — {'détecté' if reachable else 'NON détecté'} ({base})."
            )
        hint = backend_hint(self.backend, self.config, reachable)
        if hint:
            lines.append(hint)
        if IS_WINDOWS and installed_menu_command() != expected_menu_command():
            lines.append("Menu contextuel : non installé (ou mauvais chemin) — lancer avec --install-menu.")
        for line in lines:
            self.after(0, lambda text=line: self._append(text + "\n", "meta"))

    def _install_menu(self):
        rc = install_context_menu()
        if rc == 0:
            messagebox.showinfo(
                "MistralDePoche",
                f"Entrée « {MENU_LABEL} » installée : clic droit sur une sélection → « {MENU_LABEL} ».",
            )
            self._append("Menu contextuel installé ✔\n", "meta")
        else:
            messagebox.showerror("MistralDePoche", "Échec de l'installation du menu contextuel.")

    def _append(self, text: str, tag: str):
        self.conversation.configure(state="normal")
        self.conversation.insert("end", text, tag)
        self.conversation.configure(state="disabled")
        self.conversation.see("end")

    def _on_enter(self, _event):
        self._send()
        return "break"

    def _send(self):
        user_text = self.entry.get("1.0", "end").strip()
        if not user_text:
            return
        self.entry.delete("1.0", "end")
        self._append(f"🧑 {user_text}\n\n", "user")
        messages = build_messages(self.selected_text, self.history, user_text)
        self.history.append({"role": "user", "content": user_text})
        model = poc_model(self.config, self.backend)
        self._append("✨ ", "assistant")

        def on_chunk(piece: str):
            self.after(0, lambda: self._append(piece, "assistant"))

        def worker():
            try:
                reply = chat(
                    backend=self.backend,
                    config=self.config,
                    model=model,
                    messages=messages,
                    on_chunk=on_chunk,
                )
            except Exception as exc:
                self.after(0, lambda: self._append(f"\n⚠️ {exc}\n\n", "error"))
                return
            self.history.append({"role": "assistant", "content": reply})
            self.after(0, lambda: self._append("\n\n", "assistant"))

        threading.Thread(target=worker, daemon=True).start()

    def _copy_last_reply(self):
        last_assistant = next(
            (m["content"] for m in reversed(self.history) if m["role"] == "assistant"),
            "",
        )
        if not last_assistant:
            self._append("(aucune réponse à copier pour l'instant)\n\n", "meta")
            return
        self.clipboard_clear()
        self.clipboard_append(last_assistant)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="MistralDePoche (POC) : discute avec Mistral du texte sélectionné."
    )
    parser.add_argument(
        "--text", default=None,
        help="Texte passé directement (sinon capture de la sélection).",
    )
    parser.add_argument(
        "--no-capture", action="store_true",
        help="Ne pas capturer la sélection (fenêtre de chat simple).",
    )
    parser.add_argument(
        "--install-menu", action="store_true",
        help="Installe l'entrée de menu contextuel Windows (HKCU) pointant vers cet exécutable, puis quitte.",
    )
    args = parser.parse_args()

    if args.install_menu:
        rc = install_context_menu()
        if IS_WINDOWS:
            if rc == 0:
                messagebox.showinfo(
                    "MistralDePoche",
                    f"Entrée « {MENU_LABEL} » installée dans le menu contextuel (clic droit).",
                )
            else:
                messagebox.showerror("MistralDePoche", "Échec de l'installation du menu contextuel.")
        return rc
    if args.text is not None:
        selected = args.text
    elif args.no_capture:
        selected = ""
    else:
        selected = get_selected_text() or clipboard_text()

    app = ChatPoc(selected_text=selected)
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
