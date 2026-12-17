"""Entry point for S.Connector Laptop Agent."""

import asyncio
import base64
from datetime import datetime
import json
import logging
from pathlib import Path
import sys
import threading
import time
import uuid
import pyperclip

from audio_manager import AudioManager
from config import load_config
from input_controller import (
    handle_keyboard_key,
    handle_keyboard_type,
    handle_mouse_click,
    handle_mouse_move,
    handle_system_action,
    handle_tap_screen,
)
from network_client import NetworkBridge
from screen_streamer import ScreenStreamer
from ui import CompanionUI


def main() -> None:
    cfg = load_config()
    log_path = cfg.history_file.parent / "agent.log"

    # In --windowed PyInstaller EXEs, stdout/stderr are None; redirect to agent.log
    if sys.stdout is None:
        sys.stdout = open(log_path, "a", encoding="utf-8", buffering=1)
    if sys.stderr is None:
        sys.stderr = open(log_path, "a", encoding="utf-8", buffering=1)

    logging.basicConfig(
        filename=str(log_path),
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )
    logging.info("S.Connector Agent starting...")

    streamer = ScreenStreamer(
        fps=cfg.screen_fps,
        quality=cfg.screen_quality,
        max_width=cfg.screen_max_width,
    )
    audio = AudioManager(cfg.voice_notes_dir)
    auto_play_state = {"enabled": cfg.auto_play_voice_notes}

    ui_ref: dict[str, CompanionUI | None] = {"ui": None}
    history_lock = threading.Lock()
    history_items: list[dict] = []

    if cfg.history_file.exists():
        try:
            loaded = json.loads(cfg.history_file.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                history_items = loaded
        except Exception:
            history_items = []

    def save_history_item(entry: dict) -> None:
        with history_lock:
            history_items.append(entry)
            # Keep last 500 items so file stays fast
            trimmed = history_items[-500:]
            try:
                cfg.history_file.write_text(
                    json.dumps(trimmed, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
            except Exception:
                pass

    def on_message(msg: dict) -> None:
        try:
            _handle_message(msg)
        except Exception as exc:
            logging.exception("Error handling message %s: %s", msg.get("type"), exc)

    def _handle_message(msg: dict) -> None:
        mtype = msg.get("type")

        if mtype == "mouse_move":
            handle_mouse_move(msg.get("dx", 0), msg.get("dy", 0))
        elif mtype == "mouse_click":
            handle_mouse_click(msg.get("button", "left"), msg.get("dy", 0))
        elif mtype == "tap_screen":
            handle_tap_screen(
                msg.get("x_norm", 0.5),
                msg.get("y_norm", 0.5),
                streamer.get_primary_monitor_rect(),
                double=bool(msg.get("double", False)),
            )
        elif mtype == "keyboard_type":
            handle_keyboard_type(msg.get("text", ""))
        elif mtype == "keyboard_key":
            handle_keyboard_key(msg.get("key", ""))
        elif mtype == "system_action":
            handle_system_action(msg.get("action", ""))
        elif mtype == "stream_control":
            streamer.enabled = bool(msg.get("enabled", False))
            if "fps" in msg:
                streamer.fps = max(1, min(30, int(msg["fps"])))
            if "quality" in msg:
                streamer.quality = max(15, min(95, int(msg["quality"])))
        elif mtype == "chat_text":
            text = str(msg.get("text", ""))
            if text:
                try:
                    pyperclip.copy(text)
                except Exception:
                    pass
                save_history_item({"kind": "text", "sender": "Phone (Auto-copied)", "text": text})
                if ui_ref["ui"]:
                    ui_ref["ui"].append_chat("Phone (Auto-copied)", text)
        elif mtype == "voice_note":
            b64 = msg.get("audio_b64", "")
            fmt = msg.get("format", "wav")
            if b64:
                saved_path = audio.save_incoming_voice_note(b64, fmt)
                label = f"Phone ({saved_path.name})"
                save_history_item({"kind": "voice", "label": label, "path": str(saved_path)})
                if ui_ref["ui"]:
                    ui_ref["ui"].add_voice_note(label, saved_path)
                if auto_play_state["enabled"]:
                    audio.play_file(saved_path)
        elif mtype == "image_share":
            b64 = msg.get("image_b64", "")
            ext = str(msg.get("format", "jpg")).strip().lower().lstrip(".") or "jpg"
            if b64:
                ts_name = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
                img_path = cfg.images_dir / f"img_{ts_name}.{ext}"
                img_path.write_bytes(base64.b64decode(b64))
                save_history_item({"kind": "image", "sender": "Phone", "path": str(img_path)})
                if ui_ref["ui"]:
                    ui_ref["ui"].add_image_card("Phone", img_path)

    def on_status(channel: str, status_text: str) -> None:
        if ui_ref["ui"]:
            ui_ref["ui"].update_status(channel, status_text)

    bridge = NetworkBridge(
        relay_url=cfg.relay_url,
        room_id=cfg.room_id,
        secret_token=cfg.secret_token,
        enable_lan=cfg.enable_lan_server,
        lan_port=cfg.local_lan_port,
        on_message=on_message,
        on_status=on_status,
    )

    def send_text_to_mobile(text: str) -> None:
        save_history_item({"kind": "text", "sender": "Laptop", "text": text})
        if ui_ref["ui"]:
            ui_ref["ui"].append_chat("Laptop", text)
        bridge.send_json_threadsafe(
            {
                "type": "chat_text",
                "id": str(uuid.uuid4()),
                "text": text,
                "sender": "laptop",
                "ts": int(time.time() * 1000),
            }
        )

    def send_image_to_mobile(file_path: Path) -> None:
        if not file_path.exists():
            return
        raw_bytes = file_path.read_bytes()
        b64 = base64.b64encode(raw_bytes).decode("ascii")
        ext = file_path.suffix.lstrip(".").lower() or "jpg"
        save_history_item({"kind": "image", "sender": "Laptop", "path": str(file_path)})
        if ui_ref["ui"]:
            ui_ref["ui"].add_image_card("Laptop", file_path)
        bridge.send_json_threadsafe(
            {
                "type": "image_share",
                "id": str(uuid.uuid4()),
                "image_b64": b64,
                "format": ext,
                "sender": "laptop",
                "ts": int(time.time() * 1000),
            }
        )

    def toggle_record() -> bool:
        if not audio.is_recording:
            audio.start_recording()
            return True
        result = audio.stop_recording()
        if result:
            b64, duration_ms = result
            msg_txt = f"Sent voice note ({duration_ms / 1000:.1f}s)"
            save_history_item({"kind": "text", "sender": "Laptop", "text": msg_txt})
            if ui_ref["ui"]:
                ui_ref["ui"].append_chat("Laptop", msg_txt)
            bridge.send_json_threadsafe(
                {
                    "type": "voice_note",
                    "id": str(uuid.uuid4()),
                    "audio_b64": b64,
                    "format": "wav",
                    "duration_ms": duration_ms,
                    "sender": "laptop",
                    "ts": int(time.time() * 1000),
                }
            )
        return False

    ui = CompanionUI(
        on_send_text=send_text_to_mobile,
        on_toggle_record=toggle_record,
        on_play_voice=audio.play_file,
        on_toggle_autoplay=lambda v: auto_play_state.__setitem__("enabled", v),
        on_send_image=send_image_to_mobile,
        voice_notes_dir=cfg.voice_notes_dir,
        initial_autoplay=cfg.auto_play_voice_notes,
        relay_url=cfg.relay_url,
        room_id=cfg.room_id,
        secret_token=cfg.secret_token,
    )
    ui_ref["ui"] = ui

    # Restore saved chat history into UI
    for item in history_items:
        kind = item.get("kind")
        if kind == "text":
            ui.append_chat(item.get("sender", "Chat"), item.get("text", ""))
        elif kind == "voice":
            p = Path(item.get("path", ""))
            if p.exists():
                ui.add_voice_note(item.get("label", p.name), p)
        elif kind == "image":
            p = Path(item.get("path", ""))
            if p.exists():
                ui.add_image_card(item.get("sender", "Image"), p)

    async def screen_stream_loop() -> None:
        while True:
            if streamer.enabled:
                try:
                    b64, w, h = await asyncio.to_thread(streamer.capture_frame_b64)
                    await bridge.send_json(
                        {
                            "type": "screen_frame",
                            "data": b64,
                            "width": w,
                            "height": h,
                            "ts": int(time.time() * 1000),
                        }
                    )
                except Exception:
                    pass
                await asyncio.sleep(1.0 / max(1, streamer.fps))
            else:
                await asyncio.sleep(0.25)

    async def runner() -> None:
        await asyncio.gather(bridge.run(), screen_stream_loop())

    def run_bg_loop() -> None:
        while True:
            try:
                asyncio.run(runner())
                break
            except Exception as exc:
                logging.exception("Background loop crashed, restarting in 2s: %s", exc)
                time.sleep(2.0)

    bg_thread = threading.Thread(target=run_bg_loop, daemon=True)
    bg_thread.start()

    try:
        ui.run()
    finally:
        bridge.stop()


if __name__ == "__main__":
    main()
