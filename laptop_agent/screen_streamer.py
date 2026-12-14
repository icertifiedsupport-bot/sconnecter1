"""Lightweight JPEG screen capture using mss and Pillow."""

import base64
import io
import mss
from PIL import Image


class ScreenStreamer:
    """Captures the primary monitor and encodes lightweight JPEG frames."""

    def __init__(self, fps: int = 8, quality: int = 45, max_width: int = 1280):
        self.fps = fps
        self.quality = quality
        self.max_width = max_width
        self.enabled = False
        self._sct = None
        self.primary_monitor: dict | None = None

    def _ensure_sct(self) -> mss.mss:
        if self._sct is None:
            self._sct = mss.mss()
            # monitors[1] is the primary monitor; monitors[0] is virtual all-in-one
            self.primary_monitor = (
                self._sct.monitors[1] if len(self._sct.monitors) > 1 else self._sct.monitors[0]
            )
        return self._sct

    def get_primary_monitor_rect(self) -> dict | None:
        self._ensure_sct()
        return self.primary_monitor

    def capture_frame_b64(self) -> tuple[str, int, int]:
        """Capture primary screen and return (base64_jpeg, width, height)."""
        sct = self._ensure_sct()
        mon = self.primary_monitor or sct.monitors[1]
        raw = sct.grab(mon)

        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
        if img.width > self.max_width:
            ratio = self.max_width / float(img.width)
            new_h = max(1, int(img.height * ratio))
            img = img.resize((self.max_width, new_h), Image.Resampling.BILINEAR)

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=self.quality, optimize=True)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return b64, img.width, img.height
