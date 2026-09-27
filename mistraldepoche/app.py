"""Fenêtre de chat Tkinter : discussion avec Mistral ou un agent personnalisé."""

import threading
import tkinter as tk
from tkinter import font as tkfont
from tkinter import scrolledtext, ttk

from .agents import agent_model, load_agents
from .backends import BackendError, chat
from .capture import context_prompt, detect_app_context
from .config import load_config, resolve_backend

BG = "#f4f0fa"
ACCENT = "#fb5607"
BG_DARK = "#e6e0ef"


class ChatApp(tk.Tk):
    def __init__(self, selected_text: str = "", app_context: str = "other"):
        super().__init__()
        self.withdraw()
        self.selected_text = selected_text
        self.app_context = app_context
        self.config = load_config()
        self.agents = load_agents()
        self.backend = resolve_backend(self.config)
        self.history: list = []
        self._build_ui()
        self._center_and_show()

    def _build_ui(self):
        self.title("MistralDePoche — discuter de la sélection")
        self.configure(bg=BG)
        self.attributes("-topmost", True)
        try:
            self.tk.call("tk", "scaling", 1.15)
            default_font = tkfont.nametofont("TkDefaultFont")
            default_font.configure(size=11)
        except tk.TclError:
            pass

        if not self.agents:
            self._show_error("Aucun agent trouvé dans le dossier agents/ (fichiers JSON).")
            return

        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=12, pady=(10, 6))
        tk.Label(top, text="Agent :", bg=BG, fg="#444").pack(side="left")
        self.agent_var = tk.StringVar()
        agent_menu = ttk.Combobox(
            top,
            textvariable=self.agent_var,
            state="readonly",
            width=28,
            values=[a["name"] for a in self.agents.values()],
        )
        agent_menu.pack(side="left", padx=(6, 12))
        default_id = self.config.get("default_agent")
        if default_id not in self.agents:
            default_id = next(iter(self.agents))
        self.agent_var.set(self.agents[default_id]["name"])
        agent_menu.bind("<<ComboboxSelected>>", lambda e: self._new_conversation())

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
        self.conversation.tag_configure("meta", foreground="#999")

        bottom = tk.Frame(self, bg=BG)
        bottom.pack(fill="x", padx=12, pady=(2, 10))
        self.entry = tk.Text(bottom, height=3, wrap="word", relief="solid", borderwidth=1)
        self.entry.pack(side="left", fill="both", expand=True)
        self.entry.bind("<Return>", self._on_enter)
        self.entry.bind("<Shift-Return>", lambda e: None)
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
            self.entry.insert("1.0", context_prompt(self.app_context))
            self.entry.focus_set()

    def _center_and_show(self):
        self.update_idletasks()
        width, height = 560, 640
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{width}x{height}+{(sw - width) // 2}+{(sh - height) // 3}")
        self.deiconify()

    def _show_error(self, message: str):
        box = tk.Label(self, text=message, bg=BG, fg="#c0392b", wraplength=420, justify="left")
        box.pack(padx=20, pady=20)

    def _append(self, text: str, tag: str):
        self.conversation.configure(state="normal")
        self.conversation.insert("end", text, tag)
        self.conversation.configure(state="disabled")
        self.conversation.see("end")

    def _new_conversation(self):
        self.history = []
        self.conversation.configure(state="normal")
        self.conversation.delete("1.0", "end")
        self.conversation.configure(state="disabled")

    def _on_enter(self, _event):
        self._send()
        return "break"

    def _current_agent(self):
        for agent in self.agents.values():
            if agent["name"] == self.agent_var.get():
                return agent
        return next(iter(self.agents.values()))

    def _send(self):
        user_text = self.entry.get("1.0", "end").strip()
        if not user_text:
            return
        self.entry.delete("1.0", "end")
        self._append(f"🧑 {user_text}\n\n", "user")

        agent = self._current_agent()
        messages = []
        system_prompt = agent.get("system_prompt")
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        if self.selected_text:
            messages.append({
                "role": "system",
                "content": f"Texte sélectionné par l'utilisateur (contexte) :\n\"\"\"\n{self.selected_text}\n\"\"\"",
            })
        self.history.append({"role": "user", "content": user_text})
        messages.extend(self.history)

        model = agent_model(agent, self.backend)
        temperature = agent.get("temperature")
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
                    temperature=temperature,
                    on_chunk=on_chunk,
                )
            except BackendError as exc:
                self.after(0, lambda: self._append(f"\n⚠️ {exc}\n\n", "error"))
                return
            self.history.append({"role": "assistant", "content": reply})
            self.after(0, lambda: self._append("\n\n", "assistant"))

        threading.Thread(target=worker, daemon=True).start()

    def _copy_last_reply(self):
        if not self.history:
            return
        last_assistant = next(
            (m["content"] for m in reversed(self.history) if m["role"] == "assistant"),
            "",
        )
        if not last_assistant:
            return
        self.clipboard_clear()
        self.clipboard_append(last_assistant)


def run(selected_text: str = "", app_context: str = "other") -> None:
    app = ChatApp(selected_text=selected_text, app_context=app_context)
    app.mainloop()


def run_with_capture() -> None:
    from .capture import active_window_process_name, get_selected_text

    selected = get_selected_text()
    context = detect_app_context(active_window_process_name())
    run(selected_text=selected, app_context=context)
