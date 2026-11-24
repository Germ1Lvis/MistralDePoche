"""POC exécutable MistralDePoche : micro-fonctions de base uniquement.

- capture de la sélection (Ctrl+C simulé sur Windows, presse-papier restauré)
- fenêtre de chat Tkinter toujours au-dessus
- streaming vers l'API Mistral (MISTRAL_API_KEY) ou Ollama local en repli
- bouton « Copier la réponse »

Hors périmètre POC (à ajuster plus tard) : choix d'agent, prompts contextuels
par application, entrée de menu contextuel Windows, injection dans la sélection.

Usage : MistralDePoche-POC.exe [--text "..."] [--no-capture]
"""

import argparse
import sys
import threading
import tkinter as tk
from tkinter import scrolledtext

from mistraldepoche.backends import BackendError, chat
from mistraldepoche.capture import context_prompt, get_selected_text
from mistraldepoche.config import load_config, resolve_backend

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
            except BackendError as exc:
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
    args = parser.parse_args()

    if args.text is not None:
        selected = args.text
    elif args.no_capture:
        selected = ""
    else:
        selected = get_selected_text()

    app = ChatPoc(selected_text=selected)
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
