"""Entry point for S.Connector Laptop Agent."""

import asyncio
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
    streamer = ScreenStreamer(
        fps=cfg.screen_fps,
        quality=cfg.screen_quality,
        max_width=cfg.screen_max_width,
    )
    audio = AudioManager(cfg.voice_notes_dir)
    auto_play_state = {"enabled": cfg.auto_play_voice_notes}

    ui_ref: dict[str, CompanionUI | None] = {"ui": None}
    bridge_ref: dict[str, NetworkBridge | None] = {"bridge": None}

    def on_message(msg: dict) -> None:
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
                if ui_ref["ui"]:
                    ui_ref["ui"].append_chat("Phone (Auto-copied)", text)
        elif mtype == "voice_note":
            b64 = msg.get("audio_b64", "")
            fmt = msg.get("format", "wav")
            if b64:
                saved_path = audio.save_incoming_voice_note(b64, fmt)
                if ui_ref["ui"]:
                    ui_ref["ui"].add_voice_note(f"Phone ({saved_path.name})", saved_path)
                if auto_play_state["enabled"]:
                    audio.play_file(saved_path)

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
    bridge_ref["bridge"] = bridge

    def send_text_to_mobile(text: str) -> None:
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

    def toggle_record() -> bool:
        if not audio.is_recording:
            audio.start_recording()
            return True
        result = audio.stop_recording()
        if result:
            b64, duration_ms = result
            if ui_ref["ui"]:
                ui_ref["ui"].append_chat("Laptop", f"Sent voice note ({duration_ms / 1000:.1f}s)")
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
        voice_notes_dir=cfg.voice_notes_dir,
        initial_autoplay=cfg.auto_play_voice_notes,
    )
    ui_ref["ui"] = ui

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

    bg_thread = threading.Thread(target=lambda: asyncio.run(runner()), daemon=True)
    bg_thread.start()

    try:
        ui.run()
    finally:
        bridge.stop()


if __name__ == "__main__":
    main()
