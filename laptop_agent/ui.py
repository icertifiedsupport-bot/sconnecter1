"""Modern Dark Slate desktop companion UI for S.Connector Laptop Agent."""

from datetime import datetime
from pathlib import Path
import platform
import subprocess
from typing import Callable
import tkinter as tk
import pyperclip

try:
    import customtkinter as ctk

    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("dark-blue")
    HAS_CTK = True
except ImportError:
    ctk = None
    HAS_CTK = False

BG_DARK = "#0F172A"
CARD_BG = "#1E293B"
ACCENT_CYAN = "#06B6D4"
ACCENT_INDIGO = "#6366F1"
TEXT_MUTED = "#94A3B8"


class CompanionUI:
    """Clean, uncluttered Dark Slate companion window for messages, voice notes, and status."""

    def __init__(
        self,
        on_send_text: Callable[[str], None],
        on_toggle_record: Callable[[], bool],
        on_play_voice: Callable[[Path], None],
        on_toggle_autoplay: Callable[[bool], None],
        voice_notes_dir: Path | None = None,
        initial_autoplay: bool = False,
    ):
        self.on_send_text = on_send_text
        self.on_toggle_record = on_toggle_record
        self.on_play_voice = on_play_voice
        self.on_toggle_autoplay = on_toggle_autoplay
        self.voice_notes_dir = voice_notes_dir

        if HAS_CTK:
            self.root = ctk.CTk(fg_color=BG_DARK)
        else:
            self.root = tk.Tk()
            self.root.configure(bg=BG_DARK)

        self.root.title("PC Remote Hub — S.Connector")
        self.root.geometry("460x660")
        self.root.minsize(400, 520)

        self._is_recording = False
        self._rec_seconds = 0
        self._rec_timer_id = None
        self._build_ui(initial_autoplay)

    def _open_voice_folder(self) -> None:
        if not self.voice_notes_dir:
            return
        self.voice_notes_dir.mkdir(parents=True, exist_ok=True)
        sys_os = platform.system()
        if sys_os == "Windows":
            subprocess.Popen(["explorer", str(self.voice_notes_dir)])
        elif sys_os == "Darwin":
            subprocess.Popen(["open", str(self.voice_notes_dir)])
        else:
            subprocess.Popen(["xdg-open", str(self.voice_notes_dir)])

    def _build_ui(self, initial_autoplay: bool) -> None:
        if not HAS_CTK:
            self._build_tk_fallback(initial_autoplay)
            return

        # Top Header Card
        header = ctk.CTkFrame(self.root, fg_color=CARD_BG, corner_radius=14)
        header.pack(fill="x", padx=14, pady=(14, 8))

        top_row = ctk.CTkFrame(header, fg_color="transparent")
        top_row.pack(fill="x", padx=14, pady=(12, 4))

        ctk.CTkLabel(
            top_row,
            text="PC Remote Hub",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color="#F8FAFC",
        ).pack(side="left")

        self.relay_lbl = ctk.CTkLabel(
            top_row,
            text="● Connecting...",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#F59E0B",
        )
        self.relay_lbl.pack(side="right")

        sub_row = ctk.CTkFrame(header, fg_color="transparent")
        sub_row.pack(fill="x", padx=14, pady=(0, 6))

        self.lan_lbl = ctk.CTkLabel(
            sub_row,
            text="LAN: Starting...",
            font=ctk.CTkFont(size=11),
            text_color=TEXT_MUTED,
        )
        self.lan_lbl.pack(side="left")

        ctk.CTkButton(
            sub_row,
            text="📁 Voice Folder",
            width=105,
            height=26,
            corner_radius=8,
            fg_color="#334155",
            hover_color="#475569",
            font=ctk.CTkFont(size=11),
            command=self._open_voice_folder,
        ).pack(side="right")

        self.autoplay_var = tk.BooleanVar(value=initial_autoplay)
        ctk.CTkSwitch(
            header,
            text="Auto-play incoming voice notes",
            variable=self.autoplay_var,
            progress_color=ACCENT_CYAN,
            font=ctk.CTkFont(size=12),
            command=lambda: self.on_toggle_autoplay(self.autoplay_var.get()),
        ).pack(anchor="w", padx=14, pady=(2, 12))

        # Scrollable Feed Header
        ctk.CTkLabel(
            self.root,
            text="Recent Messages & Voice Notes",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=TEXT_MUTED,
        ).pack(anchor="w", padx=16, pady=(4, 4))

        self.feed_frame = ctk.CTkScrollableFrame(
            self.root,
            fg_color=BG_DARK,
            corner_radius=12,
        )
        self.feed_frame.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        # Bottom Composer Card
        composer = ctk.CTkFrame(self.root, fg_color=CARD_BG, corner_radius=14)
        composer.pack(fill="x", padx=14, pady=(0, 14))

        input_row = ctk.CTkFrame(composer, fg_color="transparent")
        input_row.pack(fill="x", padx=10, pady=(10, 8))

        self.text_entry = ctk.CTkEntry(
            input_row,
            placeholder_text="Write text or link to send to phone...",
            fg_color=BG_DARK,
            border_color="#334155",
            height=36,
        )
        self.text_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.text_entry.bind("<Return>", lambda _e: self._handle_send_text())

        ctk.CTkButton(
            input_row,
            text="Send",
            width=76,
            height=36,
            fg_color=ACCENT_INDIGO,
            hover_color="#4F46E5",
            command=self._handle_send_text,
        ).pack(side="right")

        voice_row = ctk.CTkFrame(composer, fg_color="transparent")
        voice_row.pack(fill="x", padx=10, pady=(0, 10))

        self.record_btn = ctk.CTkButton(
            voice_row,
            text="🎤 Record Voice Note",
            height=34,
            fg_color="#0284C7",
            hover_color="#0369A1",
            command=self._handle_record_toggle,
        )
        self.record_btn.pack(side="left", fill="x", expand=True)

        self.rec_status_lbl = ctk.CTkLabel(
            voice_row,
            text="",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#EF4444",
        )
        self.rec_status_lbl.pack(side="right", padx=(8, 0))

    def _build_tk_fallback(self, initial_autoplay: bool) -> None:
        header = tk.Frame(self.root, bg=CARD_BG, padx=12, pady=10)
        header.pack(fill="x", padx=12, pady=10)
        tk.Label(header, text="PC Remote Hub", fg="white", bg=CARD_BG, font=("Segoe UI", 14, "bold")).pack(anchor="w")
        self.relay_lbl = tk.Label(header, text="● Connecting...", fg="#F59E0B", bg=CARD_BG)
        self.relay_lbl.pack(anchor="w")
        self.lan_lbl = tk.Label(header, text="LAN: Starting...", fg=TEXT_MUTED, bg=CARD_BG)
        self.lan_lbl.pack(anchor="w")
        self.autoplay_var = tk.BooleanVar(value=initial_autoplay)
        tk.Checkbutton(
            header,
            text="Auto-play incoming voice notes",
            variable=self.autoplay_var,
            fg="white",
            bg=CARD_BG,
            selectcolor=BG_DARK,
            command=lambda: self.on_toggle_autoplay(self.autoplay_var.get()),
        ).pack(anchor="w")

        self.feed_frame = tk.Frame(self.root, bg=BG_DARK)
        self.feed_frame.pack(fill="both", expand=True, padx=12, pady=6)

        row = tk.Frame(self.root, bg=BG_DARK)
        row.pack(fill="x", padx=12, pady=6)
        self.text_entry = tk.Entry(row, bg=CARD_BG, fg="white", insertbackground="white")
        self.text_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.text_entry.bind("<Return>", lambda _e: self._handle_send_text())
        tk.Button(row, text="Send", command=self._handle_send_text, bg=ACCENT_INDIGO, fg="white").pack(side="right")

        self.record_btn = tk.Button(
            self.root,
            text="Record Voice Note",
            command=self._handle_record_toggle,
            bg="#0284C7",
            fg="white",
        )
        self.record_btn.pack(fill="x", padx=12, pady=(4, 12))
        self.rec_status_lbl = tk.Label(self.root, text="", fg="#EF4444", bg=BG_DARK)
        self.rec_status_lbl.pack()

    def _handle_send_text(self) -> None:
        text = self.text_entry.get().strip()
        if not text:
            return
        self.text_entry.delete(0, "end")
        self.on_send_text(text)

    def _tick_record_timer(self) -> None:
        if not self._is_recording:
            return
        mins, secs = divmod(self._rec_seconds, 60)
        self.rec_status_lbl.configure(text=f"● REC {mins}:{secs:02d}")
        self._rec_seconds += 1
        self._rec_timer_id = self.root.after(1000, self._tick_record_timer)

    def _handle_record_toggle(self) -> None:
        is_now_recording = self.on_toggle_record()
        self._is_recording = is_now_recording
        if is_now_recording:
            self._rec_seconds = 0
            if HAS_CTK:
                self.record_btn.configure(text="⏹ Stop & Send", fg_color="#DC2626", hover_color="#B91C1C")
            else:
                self.record_btn.configure(text="Stop & Send", bg="#DC2626")
            self._tick_record_timer()
        else:
            if self._rec_timer_id:
                self.root.after_cancel(self._rec_timer_id)
                self._rec_timer_id = None
            self.rec_status_lbl.configure(text="")
            if HAS_CTK:
                self.record_btn.configure(text="🎤 Record Voice Note", fg_color="#0284C7", hover_color="#0369A1")
            else:
                self.record_btn.configure(text="Record Voice Note", bg="#0284C7")

    def update_status(self, channel: str, text: str) -> None:
        def _apply():
            if channel == "relay":
                color = "#22C55E" if text == "Connected" else "#F59E0B"
                if HAS_CTK:
                    self.relay_lbl.configure(text=f"● Relay {text}", text_color=color)
                else:
                    self.relay_lbl.configure(text=f"● Relay {text}", fg=color)
            elif channel == "lan":
                if HAS_CTK:
                    self.lan_lbl.configure(text=f"LAN: {text}")
                else:
                    self.lan_lbl.configure(text=f"LAN: {text}")

        self.root.after(0, _apply)

    def append_chat(self, sender: str, text: str) -> None:
        ts = datetime.now().strftime("%I:%M %p").lstrip("0")

        def _apply():
            if not HAS_CTK:
                lbl = tk.Label(
                    self.feed_frame,
                    text=f"[{sender} • {ts}] {text}",
                    fg="white",
                    bg=CARD_BG,
                    anchor="w",
                    justify="left",
                    wraplength=380,
                    padx=8,
                    pady=6,
                )
                lbl.pack(fill="x", pady=3)
                return

            is_phone = "Phone" in sender or "Mobile" in sender
            card = ctk.CTkFrame(
                self.feed_frame,
                fg_color=CARD_BG if is_phone else "#172554",
                corner_radius=12,
            )
            card.pack(fill="x", pady=4, padx=4)

            top = ctk.CTkFrame(card, fg_color="transparent")
            top.pack(fill="x", padx=10, pady=(8, 2))

            badge_text = f"{sender} • {ts}"
            ctk.CTkLabel(
                top,
                text=badge_text,
                font=ctk.CTkFont(size=11, weight="bold"),
                text_color=ACCENT_CYAN if is_phone else "#93C5FD",
            ).pack(side="left")

            ctk.CTkButton(
                top,
                text="Copy",
                width=52,
                height=22,
                corner_radius=6,
                fg_color="#334155",
                hover_color="#475569",
                font=ctk.CTkFont(size=11),
                command=lambda t=text: pyperclip.copy(t),
            ).pack(side="right")

            ctk.CTkLabel(
                card,
                text=text,
                font=ctk.CTkFont(size=13),
                text_color="#F1F5F9",
                wraplength=360,
                justify="left",
                anchor="w",
            ).pack(fill="x", padx=10, pady=(2, 10))

        self.root.after(0, _apply)

    def add_voice_note(self, label: str, path: Path) -> None:
        ts = datetime.now().strftime("%I:%M %p").lstrip("0")

        def _apply():
            if not HAS_CTK:
                row = tk.Frame(self.feed_frame, bg=CARD_BG)
                row.pack(fill="x", pady=3)
                tk.Label(row, text=f"🎤 {label} • {ts}", fg="white", bg=CARD_BG).pack(side="left", padx=6)
                tk.Button(row, text="Play", command=lambda p=path: self.on_play_voice(p), bg="#0284C7", fg="white").pack(side="right", padx=6)
                return

            card = ctk.CTkFrame(self.feed_frame, fg_color=CARD_BG, corner_radius=12)
            card.pack(fill="x", pady=4, padx=4)

            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=10, pady=8)

            ctk.CTkLabel(
                row,
                text=f"🎤 {label} • {ts}",
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color="#F1F5F9",
            ).pack(side="left")

            ctk.CTkButton(
                row,
                text="▶ Play",
                width=72,
                height=28,
                corner_radius=8,
                fg_color=ACCENT_CYAN,
                text_color="#0F172A",
                hover_color="#22D3EE",
                font=ctk.CTkFont(size=12, weight="bold"),
                command=lambda p=path: self.on_play_voice(p),
            ).pack(side="right")

        self.root.after(0, _apply)

    def run(self) -> None:
        self.root.mainloop()
