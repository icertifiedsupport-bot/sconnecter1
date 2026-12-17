"""Configuration loader for S.Connector Laptop Agent."""

from dataclasses import dataclass
import os
from pathlib import Path
import secrets
import sys
from dotenv import load_dotenv

DEFAULT_RELAY_URL = "wss://talented-compassion-production-94dce489.up.railway.app"


@dataclass
class AgentConfig:
    relay_url: str
    room_id: str
    secret_token: str
    enable_lan_server: bool
    local_lan_port: int
    screen_fps: int
    screen_quality: int
    screen_max_width: int
    auto_play_voice_notes: bool
    voice_notes_dir: Path
    images_dir: Path
    history_file: Path


def load_config() -> AgentConfig:
    if getattr(sys, "frozen", False):
        base_dir = Path(sys.executable).resolve().parent
    else:
        base_dir = Path(__file__).resolve().parent
    env_path = base_dir / ".env"
    if not env_path.exists():
        # Auto-generate permanent per-user credentials on first launch
        auto_room = f"pc-{secrets.randbelow(900000) + 100000}"
        auto_token = f"{secrets.randbelow(900000) + 100000}"
        env_path.write_text(
            f"RELAY_URL={DEFAULT_RELAY_URL}\n"
            f"ROOM_ID={auto_room}\n"
            f"SECRET_TOKEN={auto_token}\n"
            f"ENABLE_LAN_SERVER=true\n"
            f"LOCAL_LAN_PORT=8765\n"
            f"SCREEN_FPS=8\n"
            f"SCREEN_QUALITY=45\n"
            f"SCREEN_MAX_WIDTH=1280\n"
            f"AUTO_PLAY_VOICE_NOTES=false\n",
            encoding="utf-8",
        )
    load_dotenv(env_path)

    voice_dir = base_dir / "received_voice_notes"
    voice_dir.mkdir(parents=True, exist_ok=True)
    images_dir = base_dir / "received_images"
    images_dir.mkdir(parents=True, exist_ok=True)
    history_file = base_dir / "chat_history.json"

    return AgentConfig(
        relay_url=os.getenv("RELAY_URL", "").strip(),
        room_id=os.getenv("ROOM_ID", "my-laptop-room").strip(),
        secret_token=os.getenv("SECRET_TOKEN", "").strip(),
        enable_lan_server=os.getenv("ENABLE_LAN_SERVER", "true").lower() in ("1", "true", "yes"),
        local_lan_port=int(os.getenv("LOCAL_LAN_PORT", "8765")),
        screen_fps=max(1, min(30, int(os.getenv("SCREEN_FPS", "8")))),
        screen_quality=max(15, min(95, int(os.getenv("SCREEN_QUALITY", "45")))),
        screen_max_width=max(480, int(os.getenv("SCREEN_MAX_WIDTH", "1280"))),
        auto_play_voice_notes=os.getenv("AUTO_PLAY_VOICE_NOTES", "false").lower() in ("1", "true", "yes"),
        voice_notes_dir=voice_dir,
        images_dir=images_dir,
        history_file=history_file,
    )
