"""Modern sidebar-based Dark Indigo desktop companion UI for S.Connector Laptop Agent."""

from datetime import datetime
import logging
from pathlib import Path
import platform
import subprocess
import sys
from typing import Callable
import tkinter as tk
from tkinter import filedialog
from PIL import Image
import pyperclip

try:
    import customtkinter as ctk

    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("dark-blue")
    HAS_CTK = True
except ImportError:
    ctk = None
    HAS_CTK = False

BG_MAIN = "#0F111E"
BG_SIDEBAR = "#0B0D17"
CARD_BG = "#171A2B"
CARD_ALT = "#1C2036"
BORDER_SUBTLE = "#262B45"
ACCENT_PURPLE = "#5B5CF6"
ACCENT_PURPLE_HOVER = "#4F46E5"
GREEN_OK = "#22C55E"
GREEN_BG = "#0D2B22"
TEXT_PRIMARY = "#F8FAFC"
TEXT_MUTED = "#94A3B8"


class CompanionUI:
    """Modern PC Remote Hub desktop window with sidebar navigation, message cards, and voice controls."""

    def __init__(
        self,
        on_send_text: Callable[[str], None],
        on_toggle_record: Callable[[], bool],
        on_play_voice: Callable[[Path], None],
        on_toggle_autoplay: Callable[[bool], None],
        on_send_image: Callable[[Path], None] | None = None,
        voice_notes_dir: Path | None = None,
        initial_autoplay: bool = False,
        relay_url: str = "",
        room_id: str = "",
        secret_token: str = "",
    ):
        self.on_send_text = on_send_text
        self.on_toggle_record = on_toggle_record
        self.on_play_voice = on_play_voice
        self.on_toggle_autoplay = on_toggle_autoplay
        self.on_send_image = on_send_image
        self.voice_notes_dir = voice_notes_dir
        self.relay_url = relay_url
        self.room_id = room_id
        self.secret_token = secret_token

        if HAS_CTK:
            self.root = ctk.CTk(fg_color=BG_MAIN)
        else:
            self.root = tk.Tk()
            self.root.configure(bg=BG_MAIN)

        self.root.title("PC Remote Hub — S.Connector")
        self.root.geometry("920x640")
        self.root.minsize(760, 540)
        self.root.report_callback_exception = lambda exc, val, tb: logging.error(
            "Tkinter callback error: %s", val, exc_info=(exc, val, tb)
        )

        base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        icon_ico = base_dir / "app_icon.ico"
        if icon_ico.exists():
            try:
                self.root.iconbitmap(str(icon_ico))
            except Exception:
                pass
        self._logo_png = base_dir / "app_icon.png"

        self._is_recording = False
        self._rec_seconds = 0
        self._rec_timer_id = None
        self._active_tab = "messages"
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

        # Root 2-column layout: Sidebar (left) + Main Content (right)
        self.root.grid_columnconfigure(0, weight=0)
        self.root.grid_columnconfigure(1, weight=1)
        self.root.grid_rowconfigure(0, weight=1)

        # ---------------- LEFT SIDEBAR ----------------
        sidebar = ctk.CTkFrame(self.root, width=210, fg_color=BG_SIDEBAR, corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)

        # Logo + Title
        brand = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand.pack(fill="x", padx=16, pady=(22, 18))

        if self._logo_png.exists():
            pil_logo = Image.open(self._logo_png)
            self._ctk_logo = ctk.CTkImage(light_image=pil_logo, dark_image=pil_logo, size=(58, 58))
            ctk.CTkLabel(brand, image=self._ctk_logo, text="").pack(pady=(0, 8))

        ctk.CTkLabel(
            brand,
            text="PC Remote Hub",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).pack()
        ctk.CTkLabel(
            brand,
            text="S Connector",
            font=ctk.CTkFont(size=11),
            text_color=TEXT_MUTED,
        ).pack()

        # Navigation Buttons
        self._nav_btns: dict[str, ctk.CTkButton] = {}
        nav_items = [
            ("messages", "💬  Messages"),
            ("voice_files", "📁  Voice Files"),
            ("settings", "⚙  Settings"),
        ]
        for key, label in nav_items:
            btn = ctk.CTkButton(
                sidebar,
                text=label,
                anchor="w",
                height=40,
                corner_radius=10,
                font=ctk.CTkFont(size=13, weight="bold"),
                fg_color=ACCENT_PURPLE if key == "messages" else "transparent",
                hover_color=CARD_ALT,
                text_color=TEXT_PRIMARY,
                command=lambda k=key: self._switch_tab(k),
            )
            btn.pack(fill="x", padx=14, pady=4)
            self._nav_btns[key] = btn

        # Bottom Status Card in Sidebar
        side_status = ctk.CTkFrame(
            sidebar,
            fg_color=CARD_BG,
            corner_radius=12,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        side_status.pack(side="bottom", fill="x", padx=14, pady=16)

        self.side_relay_lbl = ctk.CTkLabel(
            side_status,
            text="● Connecting...",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#F59E0B",
        )
        self.side_relay_lbl.pack(anchor="w", padx=12, pady=(10, 2))

        self.side_lan_lbl = ctk.CTkLabel(
            side_status,
            text="LAN: Starting...",
            font=ctk.CTkFont(size=11),
            text_color=TEXT_MUTED,
        )
        self.side_lan_lbl.pack(anchor="w", padx=12, pady=(0, 8))

        ctk.CTkButton(
            side_status,
            text="📁  Voice Folder",
            height=32,
            corner_radius=8,
            fg_color=CARD_ALT,
            hover_color="#2A3052",
            border_width=1,
            border_color=BORDER_SUBTLE,
            font=ctk.CTkFont(size=12),
            command=self._open_voice_folder,
        ).pack(fill="x", padx=10, pady=(0, 10))

        # ---------------- RIGHT MAIN AREA ----------------
        main_area = ctk.CTkFrame(self.root, fg_color=BG_MAIN, corner_radius=0)
        main_area.grid(row=0, column=1, sticky="nsew", padx=18, pady=14)
        main_area.grid_rowconfigure(1, weight=1)
        main_area.grid_columnconfigure(0, weight=1)

        # Top Status Banner Card
        banner = ctk.CTkFrame(
            main_area,
            fg_color=CARD_BG,
            corner_radius=14,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        banner.grid(row=0, column=0, sticky="ew", pady=(0, 12))

        banner_inner = ctk.CTkFrame(banner, fg_color="transparent")
        banner_inner.pack(fill="x", padx=16, pady=12)

        badge_icon = ctk.CTkLabel(
            banner_inner,
            text="📡",
            width=40,
            height=40,
            corner_radius=20,
            fg_color="#262559",
            font=ctk.CTkFont(size=18),
        )
        badge_icon.pack(side="left", padx=(0, 12))

        title_col = ctk.CTkFrame(banner_inner, fg_color="transparent")
        title_col.pack(side="left")
        ctk.CTkLabel(
            title_col,
            text="PC Remote Hub",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).pack(anchor="w")
        self.banner_lan_lbl = ctk.CTkLabel(
            title_col,
            text="LAN Listening: 8765",
            font=ctk.CTkFont(size=11),
            text_color=TEXT_MUTED,
        )
        self.banner_lan_lbl.pack(anchor="w")

        self.relay_pill = ctk.CTkLabel(
            banner_inner,
            text="● Connecting...",
            corner_radius=16,
            fg_color="#2B2111",
            text_color="#F59E0B",
            font=ctk.CTkFont(size=12, weight="bold"),
            padx=14,
            pady=6,
        )
        self.relay_pill.pack(side="right")

        self.autoplay_var = tk.BooleanVar(value=initial_autoplay)
        ctk.CTkSwitch(
            banner_inner,
            text="Auto-play incoming voice notes",
            variable=self.autoplay_var,
            progress_color=ACCENT_PURPLE,
            font=ctk.CTkFont(size=12),
            command=lambda: self.on_toggle_autoplay(self.autoplay_var.get()),
        ).pack(side="right", padx=(0, 18))

        # Tab Container (row=1)
        self.tab_container = ctk.CTkFrame(main_area, fg_color="transparent")
        self.tab_container.grid(row=1, column=0, sticky="nsew")
        self.tab_container.grid_rowconfigure(1, weight=1)
        self.tab_container.grid_columnconfigure(0, weight=1)

        # --- Messages View ---
        self.messages_view = ctk.CTkFrame(self.tab_container, fg_color="transparent")
        self.messages_view.grid(row=0, column=0, rowspan=2, sticky="nsew")
        self.messages_view.grid_rowconfigure(1, weight=1)
        self.messages_view.grid_columnconfigure(0, weight=1)

        feed_hdr = ctk.CTkFrame(self.messages_view, fg_color="transparent")
        feed_hdr.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ctk.CTkLabel(
            feed_hdr,
            text="Recent Messages & Voice Notes",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).pack(side="left")

        self.feed_frame = ctk.CTkScrollableFrame(
            self.messages_view,
            fg_color="transparent",
            corner_radius=12,
        )
        self.feed_frame.grid(row=1, column=0, sticky="nsew")

        # --- Voice Files View ---
        self.voice_files_view = ctk.CTkFrame(self.tab_container, fg_color="transparent")
        self.voice_files_view.grid_rowconfigure(1, weight=1)
        self.voice_files_view.grid_columnconfigure(0, weight=1)

        vf_hdr = ctk.CTkFrame(self.voice_files_view, fg_color="transparent")
        vf_hdr.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ctk.CTkLabel(
            vf_hdr,
            text="Saved Voice Notes",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).pack(side="left")
        ctk.CTkButton(
            vf_hdr,
            text="↻ Refresh",
            width=84,
            height=28,
            fg_color=CARD_ALT,
            command=self._refresh_voice_files,
        ).pack(side="right")

        self.voice_files_list = ctk.CTkScrollableFrame(self.voice_files_view, fg_color="transparent")
        self.voice_files_list.grid(row=1, column=0, sticky="nsew")

        # --- Settings View ---
        self.settings_view = ctk.CTkScrollableFrame(
            self.tab_container,
            fg_color="transparent",
        )
        conn_card = ctk.CTkFrame(
            self.settings_view,
            fg_color=CARD_BG,
            corner_radius=14,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        conn_card.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(
            conn_card,
            text="Mobile Connection Details (Fixed — Never Changes)",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).pack(anchor="w", padx=18, pady=(16, 4))
        ctk.CTkLabel(
            conn_card,
            text="Copy these exact details into your Mobile App Settings:",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_MUTED,
        ).pack(anchor="w", padx=18, pady=(0, 12))

        for label_txt, val_txt in [
            ("Relay URL", self.relay_url or "Not set"),
            ("Room ID", self.room_id or "my-laptop-room"),
            ("Secret Token (6-digit)", self.secret_token or "Not set"),
        ]:
            row = ctk.CTkFrame(
                conn_card,
                fg_color=BG_MAIN,
                corner_radius=10,
                border_width=1,
                border_color=BORDER_SUBTLE,
            )
            row.pack(fill="x", padx=18, pady=5)
            left = ctk.CTkFrame(row, fg_color="transparent")
            left.pack(side="left", fill="x", expand=True, padx=12, pady=8)
            ctk.CTkLabel(
                left,
                text=label_txt,
                font=ctk.CTkFont(size=11, weight="bold"),
                text_color=TEXT_MUTED,
            ).pack(anchor="w")
            ctk.CTkLabel(
                left,
                text=val_txt,
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color="#A5B4FC",
            ).pack(anchor="w")
            ctk.CTkButton(
                row,
                text="📋 Copy",
                width=74,
                height=30,
                corner_radius=8,
                fg_color=ACCENT_PURPLE,
                hover_color=ACCENT_PURPLE_HOVER,
                font=ctk.CTkFont(size=11, weight="bold"),
                command=lambda v=val_txt: pyperclip.copy(v),
            ).pack(side="right", padx=12)

        ctk.CTkFrame(conn_card, height=10, fg_color="transparent").pack()

        info_card = ctk.CTkFrame(
            self.settings_view,
            fg_color=CARD_BG,
            corner_radius=14,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        info_card.pack(fill="x")
        ctk.CTkLabel(
            info_card,
            text="Agent Info",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=18, pady=(14, 6))
        ctk.CTkLabel(
            info_card,
            text="• Config file: laptop_agent/.env\n"
                 "• Voice notes saved to: laptop_agent/received_voice_notes/\n"
                 "• Windows Auto-start: run setup_autostart.ps1 once in PowerShell.",
            justify="left",
            text_color=TEXT_MUTED,
            font=ctk.CTkFont(size=12),
        ).pack(anchor="w", padx=18, pady=(0, 12))
        ctk.CTkButton(
            info_card,
            text="Open Voice Notes Folder",
            fg_color=CARD_ALT,
            hover_color="#2A3052",
            command=self._open_voice_folder,
        ).pack(anchor="w", padx=18, pady=(0, 14))

        # Bottom Composer Card (row=2)
        composer = ctk.CTkFrame(
            main_area,
            fg_color=CARD_BG,
            corner_radius=14,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        composer.grid(row=2, column=0, sticky="ew", pady=(10, 0))

        input_row = ctk.CTkFrame(composer, fg_color="transparent")
        input_row.pack(fill="x", padx=12, pady=(12, 8))

        self.text_entry = ctk.CTkEntry(
            input_row,
            placeholder_text="Write text or link to send to phone...",
            fg_color=BG_MAIN,
            border_color=BORDER_SUBTLE,
            height=38,
            corner_radius=10,
        )
        self.text_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.text_entry.bind("<Return>", lambda _e: self._handle_send_text())

        ctk.CTkButton(
            input_row,
            text="➤  Send",
            width=96,
            height=38,
            corner_radius=10,
            fg_color=ACCENT_PURPLE,
            hover_color=ACCENT_PURPLE_HOVER,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._handle_send_text,
        ).pack(side="right")

        voice_row = ctk.CTkFrame(composer, fg_color="transparent")
        voice_row.pack(fill="x", padx=12, pady=(0, 12))

        self.record_btn = ctk.CTkButton(
            voice_row,
            text="🎤  Record Voice Note",
            height=38,
            corner_radius=10,
            fg_color=ACCENT_PURPLE,
            hover_color=ACCENT_PURPLE_HOVER,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._handle_record_toggle,
        )
        self.record_btn.pack(side="left", fill="x", expand=True)

        ctk.CTkButton(
            voice_row,
            text="🖼  Share Image",
            width=130,
            height=38,
            corner_radius=10,
            fg_color=CARD_ALT,
            hover_color="#2A3052",
            border_width=1,
            border_color=BORDER_SUBTLE,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._handle_pick_image,
        ).pack(side="left", padx=(8, 0))

        self.rec_status_lbl = ctk.CTkLabel(
            voice_row,
            text="",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#EF4444",
        )
        self.rec_status_lbl.pack(side="right", padx=(8, 0))

    def _switch_tab(self, key: str) -> None:
        self._active_tab = key
        for k, btn in self._nav_btns.items():
            btn.configure(fg_color=ACCENT_PURPLE if k == key else "transparent")

        self.messages_view.grid_forget()
        self.voice_files_view.grid_forget()
        self.settings_view.grid_forget()

        if key == "messages":
            self.messages_view.grid(row=0, column=0, rowspan=2, sticky="nsew")
        elif key == "voice_files":
            self._refresh_voice_files()
            self.voice_files_view.grid(row=0, column=0, rowspan=2, sticky="nsew")
        elif key == "settings":
            self.settings_view.grid(row=0, column=0, rowspan=2, sticky="nsew")

    def _refresh_voice_files(self) -> None:
        if not HAS_CTK:
            return
        for child in self.voice_files_list.winfo_children():
            child.destroy()
        if not self.voice_notes_dir or not self.voice_notes_dir.exists():
            return
        files = sorted(self.voice_notes_dir.glob("*.wav"), reverse=True)
        if not files:
            ctk.CTkLabel(
                self.voice_files_list,
                text="No voice notes saved yet.",
                text_color=TEXT_MUTED,
            ).pack(pady=20)
            return
        for fp in files[:40]:
            card = ctk.CTkFrame(
                self.voice_files_list,
                fg_color=CARD_BG,
                corner_radius=12,
                border_width=1,
                border_color=BORDER_SUBTLE,
            )
            card.pack(fill="x", pady=4, padx=2)
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=12, pady=10)
            ctk.CTkLabel(
                row,
                text=f"🎤  {fp.name}",
                font=ctk.CTkFont(size=12, weight="bold"),
            ).pack(side="left")
            ctk.CTkButton(
                row,
                text="▶  Play",
                width=82,
                height=30,
                corner_radius=8,
                fg_color=ACCENT_PURPLE,
                hover_color=ACCENT_PURPLE_HOVER,
                command=lambda p=fp: self.on_play_voice(p),
            ).pack(side="right")

    def _build_tk_fallback(self, initial_autoplay: bool) -> None:
        header = tk.Frame(self.root, bg=CARD_BG, padx=12, pady=10)
        header.pack(fill="x", padx=12, pady=10)
        tk.Label(header, text="PC Remote Hub", fg="white", bg=CARD_BG, font=("Segoe UI", 14, "bold")).pack(anchor="w")
        self.side_relay_lbl = tk.Label(header, text="● Connecting...", fg="#F59E0B", bg=CARD_BG)
        self.side_relay_lbl.pack(anchor="w")
        self.side_lan_lbl = tk.Label(header, text="LAN: Starting...", fg=TEXT_MUTED, bg=CARD_BG)
        self.side_lan_lbl.pack(anchor="w")
        self.banner_lan_lbl = self.side_lan_lbl
        self.relay_pill = self.side_relay_lbl

        self.feed_frame = tk.Frame(self.root, bg=BG_MAIN)
        self.feed_frame.pack(fill="both", expand=True, padx=12, pady=6)

        row = tk.Frame(self.root, bg=BG_MAIN)
        row.pack(fill="x", padx=12, pady=6)
        self.text_entry = tk.Entry(row, bg=CARD_BG, fg="white", insertbackground="white")
        self.text_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.text_entry.bind("<Return>", lambda _e: self._handle_send_text())
        tk.Button(row, text="Send", command=self._handle_send_text, bg=ACCENT_PURPLE, fg="white").pack(side="right")

        self.record_btn = tk.Button(
            self.root,
            text="Record Voice Note",
            command=self._handle_record_toggle,
            bg=ACCENT_PURPLE,
            fg="white",
        )
        self.record_btn.pack(fill="x", padx=12, pady=(4, 12))
        self.rec_status_lbl = tk.Label(self.root, text="", fg="#EF4444", bg=BG_MAIN)
        self.rec_status_lbl.pack()

    def _handle_pick_image(self) -> None:
        if not self.on_send_image:
            return
        file_str = filedialog.askopenfilename(
            title="Select Image to Share",
            filetypes=[("Image Files", "*.png *.jpg *.jpeg *.webp *.bmp"), ("All Files", "*.*")],
        )
        if file_str:
            self.on_send_image(Path(file_str))

    def _open_file(self, path: Path) -> None:
        sys_os = platform.system()
        if sys_os == "Windows":
            subprocess.Popen(["cmd", "/c", "start", "", str(path)], shell=False)
        elif sys_os == "Darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])

    def add_image_card(self, sender: str, path: Path, ts: str | None = None) -> None:
        display_ts = ts or datetime.now().strftime("%I:%M %p").lstrip("0")

        def _apply():
            if not HAS_CTK:
                lbl = tk.Label(
                    self.feed_frame,
                    text=f"[{sender} • {display_ts}] Image: {path.name}",
                    fg="white",
                    bg=CARD_BG,
                )
                lbl.pack(fill="x", pady=3)
                return

            card = ctk.CTkFrame(
                self.feed_frame,
                fg_color=CARD_BG,
                corner_radius=12,
                border_width=1,
                border_color=BORDER_SUBTLE,
            )
            card.pack(fill="x", pady=5, padx=2)
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=12, pady=10)

            try:
                pil_img = Image.open(path)
                pil_img.thumbnail((84, 84))
                thumb = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=pil_img.size)
                lbl = ctk.CTkLabel(row, image=thumb, text="")
                lbl._thumb_ref = thumb  # keep reference
                lbl.pack(side="left", padx=(0, 12))
            except Exception:
                pass

            mid = ctk.CTkFrame(row, fg_color="transparent")
            mid.pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(
                mid,
                text=f"{sender}  •  {display_ts}",
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=TEXT_PRIMARY,
            ).pack(anchor="w")
            ctk.CTkLabel(
                mid,
                text=path.name,
                font=ctk.CTkFont(size=11),
                text_color=TEXT_MUTED,
            ).pack(anchor="w")

            ctk.CTkButton(
                row,
                text="Open",
                width=74,
                height=30,
                corner_radius=8,
                fg_color=ACCENT_PURPLE,
                hover_color=ACCENT_PURPLE_HOVER,
                command=lambda p=path: self._open_file(p),
            ).pack(side="right")

        self.root.after(0, _apply)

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
                self.record_btn.configure(text="⏹  Stop & Send", fg_color="#DC2626", hover_color="#B91C1C")
            else:
                self.record_btn.configure(text="Stop & Send", bg="#DC2626")
            self._tick_record_timer()
        else:
            if self._rec_timer_id:
                self.root.after_cancel(self._rec_timer_id)
                self._rec_timer_id = None
            self.rec_status_lbl.configure(text="")
            if HAS_CTK:
                self.record_btn.configure(
                    text="🎤  Record Voice Note",
                    fg_color=ACCENT_PURPLE,
                    hover_color=ACCENT_PURPLE_HOVER,
                )
            else:
                self.record_btn.configure(text="Record Voice Note", bg=ACCENT_PURPLE)

    def update_status(self, channel: str, text: str) -> None:
        def _apply():
            if channel == "relay":
                is_ok = text == "Connected"
                color = GREEN_OK if is_ok else "#F59E0B"
                pill_bg = GREEN_BG if is_ok else "#2B2111"
                label = f"● Relay {text}"
                if HAS_CTK:
                    self.side_relay_lbl.configure(text=label, text_color=color)
                    self.relay_pill.configure(text=label, text_color=color, fg_color=pill_bg)
                else:
                    self.side_relay_lbl.configure(text=label, fg=color)
            elif channel == "lan":
                if HAS_CTK:
                    self.side_lan_lbl.configure(text=f"LAN: {text}")
                    self.banner_lan_lbl.configure(text=f"LAN {text}")
                else:
                    self.side_lan_lbl.configure(text=f"LAN: {text}")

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
                    wraplength=500,
                    padx=8,
                    pady=6,
                )
                lbl.pack(fill="x", pady=3)
                return

            is_phone = "Phone" in sender or "Mobile" in sender
            card = ctk.CTkFrame(
                self.feed_frame,
                fg_color=CARD_BG,
                corner_radius=12,
                border_width=1,
                border_color="#1D4ED8" if not is_phone else "#15803D",
            )
            card.pack(fill="x", pady=5, padx=2)

            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=12, pady=10)

            icon_bg = "#14532D" if is_phone else "#1E1B4B"
            icon_txt = "📱" if is_phone else "💻"
            ctk.CTkLabel(
                row,
                text=icon_txt,
                width=36,
                height=36,
                corner_radius=10,
                fg_color=icon_bg,
                font=ctk.CTkFont(size=16),
            ).pack(side="left", padx=(0, 12))

            mid = ctk.CTkFrame(row, fg_color="transparent")
            mid.pack(side="left", fill="x", expand=True)

            ctk.CTkLabel(
                mid,
                text=f"{sender}  •  {ts}",
                font=ctk.CTkFont(size=11, weight="bold"),
                text_color="#86EFAC" if is_phone else "#A5B4FC",
            ).pack(anchor="w")

            ctk.CTkLabel(
                mid,
                text=text,
                font=ctk.CTkFont(size=13),
                text_color=TEXT_PRIMARY,
                wraplength=460,
                justify="left",
                anchor="w",
            ).pack(anchor="w", pady=(2, 0))

            ctk.CTkButton(
                row,
                text="📋  Copy",
                width=74,
                height=30,
                corner_radius=8,
                fg_color=CARD_ALT,
                hover_color="#2A3052",
                border_width=1,
                border_color=BORDER_SUBTLE,
                font=ctk.CTkFont(size=11),
                command=lambda t=text: pyperclip.copy(t),
            ).pack(side="right", padx=(8, 0))

        self.root.after(0, _apply)

    def add_voice_note(self, label: str, path: Path) -> None:
        ts = datetime.now().strftime("%I:%M %p").lstrip("0")

        def _apply():
            if not HAS_CTK:
                row = tk.Frame(self.feed_frame, bg=CARD_BG)
                row.pack(fill="x", pady=3)
                tk.Label(row, text=f"🎤 {label} • {ts}", fg="white", bg=CARD_BG).pack(side="left", padx=6)
                tk.Button(row, text="Play", command=lambda p=path: self.on_play_voice(p), bg=ACCENT_PURPLE, fg="white").pack(side="right", padx=6)
                return

            card = ctk.CTkFrame(
                self.feed_frame,
                fg_color=CARD_BG,
                corner_radius=12,
                border_width=1,
                border_color=BORDER_SUBTLE,
            )
            card.pack(fill="x", pady=5, padx=2)

            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=12, pady=10)

            ctk.CTkLabel(
                row,
                text="🎤",
                width=36,
                height=36,
                corner_radius=18,
                fg_color="#2E1065",
                font=ctk.CTkFont(size=16),
            ).pack(side="left", padx=(0, 12))

            mid = ctk.CTkFrame(row, fg_color="transparent")
            mid.pack(side="left", fill="x", expand=True)

            ctk.CTkLabel(
                mid,
                text=label,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=TEXT_PRIMARY,
            ).pack(anchor="w")
            ctk.CTkLabel(
                mid,
                text=ts,
                font=ctk.CTkFont(size=11),
                text_color=TEXT_MUTED,
            ).pack(anchor="w")

            ctk.CTkLabel(
                row,
                text="▁▃▆▃▁▅▇▃▁▆▄▁",
                font=ctk.CTkFont(size=14),
                text_color=TEXT_MUTED,
            ).pack(side="left", padx=12)

            ctk.CTkButton(
                row,
                text="▶  Play",
                width=82,
                height=32,
                corner_radius=8,
                fg_color=ACCENT_PURPLE,
                hover_color=ACCENT_PURPLE_HOVER,
                font=ctk.CTkFont(size=12, weight="bold"),
                command=lambda p=path: self.on_play_voice(p),
            ).pack(side="right")

        self.root.after(0, _apply)

    def run(self) -> None:
        self.root.mainloop()
