"""Lightweight JPEG screen capture using mss and Pillow, with live cursor overlay."""

import base64
import io
import mss
from PIL import Image, ImageDraw
import pyautogui


class ScreenStreamer:
    """Captures the primary monitor and encodes lightweight JPEG frames."""

    def __init__(self, fps: int = 8, quality: int = 45, max_width: int = 1280):
        self.fps = fps
        self.quality = quality
        self.max_width = max_width
        self.enabled = False
        self.primary_monitor: dict | None = None

    def get_primary_monitor_rect(self) -> dict | None:
        if self.primary_monitor is None:
            with mss.mss() as sct:
                self.primary_monitor = (
                    dict(sct.monitors[1]) if len(sct.monitors) > 1 else dict(sct.monitors[0])
                )
        return self.primary_monitor

    def capture_frame_b64(self) -> tuple[str, int, int]:
        """Capture primary screen, overlay cursor, and return (base64_jpeg, width, height)."""
        # Create mss per call so it is always safe inside asyncio.to_thread workers on Windows
        with mss.mss() as sct:
            mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            self.primary_monitor = dict(mon)
            raw = sct.grab(mon)

        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
        scale = 1.0
        if img.width > self.max_width:
            scale = self.max_width / float(img.width)
            new_h = max(1, int(img.height * scale))
            img = img.resize((self.max_width, new_h), Image.Resampling.BILINEAR)

        # Draw a large, high-contrast mouse cursor so it is easy to see on mobile screens
        try:
            mx, my = pyautogui.position()
            rel_x = int((mx - mon["left"]) * scale)
            rel_y = int((my - mon["top"]) * scale)
            if 0 <= rel_x < img.width and 0 <= rel_y < img.height:
                draw = ImageDraw.Draw(img)
                r_outer = 16
                r_inner = 7
                draw.ellipse(
                    (rel_x - r_outer, rel_y - r_outer, rel_x + r_outer, rel_y + r_outer),
                    fill="#06B6D4",
                    outline="#FFFFFF",
                    width=3,
                )
                draw.ellipse(
                    (rel_x - r_inner, rel_y - r_inner, rel_x + r_inner, rel_y + r_inner),
                    fill="#FFFFFF",
                )
        except Exception:
            pass

        buf = io.BytesIO()
        # Skip optimize=True for much faster, lower-latency real-time encoding
        img.save(buf, format="JPEG", quality=self.quality)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return b64, img.width, img.height
