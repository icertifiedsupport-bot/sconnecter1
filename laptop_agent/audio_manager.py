"""Cross-platform WAV voice note recording and playback."""

import base64
from datetime import datetime
import io
from pathlib import Path
import platform
import subprocess
import threading
import wave
import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000
CHANNELS = 1


class AudioManager:
    """Handles recording from mic and saving/playing incoming voice notes."""

    def __init__(self, save_dir: Path):
        self.save_dir = save_dir
        self.save_dir.mkdir(parents=True, exist_ok=True)
        self._recording = False
        self._frames: list[np.ndarray] = []
        self._stream: sd.InputStream | None = None
        self._lock = threading.Lock()

    @property
    def is_recording(self) -> bool:
        return self._recording

    def start_recording(self) -> None:
        with self._lock:
            if self._recording:
                return
            self._frames = []
            self._recording = True

            def callback(indata, frames, time_info, status):
                if self._recording:
                    self._frames.append(indata.copy())

            self._stream = sd.InputStream(
                samplerate=SAMPLE_RATE,
                channels=CHANNELS,
                dtype="int16",
                callback=callback,
            )
            self._stream.start()

    def stop_recording(self) -> tuple[str, int] | None:
        """Stop recording and return (base64_wav, duration_ms) or None if empty."""
        with self._lock:
            if not self._recording:
                return None
            self._recording = False
            if self._stream is not None:
                self._stream.stop()
                self._stream.close()
                self._stream = None

            if not self._frames:
                return None

            audio_data = np.concatenate(self._frames, axis=0)
            duration_ms = int((len(audio_data) / SAMPLE_RATE) * 1000)

            buf = io.BytesIO()
            with wave.open(buf, "wb") as wf:
                wf.setnchannels(CHANNELS)
                wf.setsampwidth(2)  # 16-bit PCM
                wf.setframerate(SAMPLE_RATE)
                wf.writeframes(audio_data.tobytes())

            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return b64, duration_ms

    def save_incoming_voice_note(self, audio_b64: str, fmt: str = "wav") -> Path:
        """Decode base64 audio and save with timestamp into received_voice_notes/."""
        ext = (fmt or "wav").strip().lower().lstrip(".")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        file_path = self.save_dir / f"voice_{timestamp}.{ext}"
        raw_bytes = base64.b64decode(audio_b64)
        file_path.write_bytes(raw_bytes)
        return file_path

    def play_file(self, file_path: Path) -> None:
        """Play a voice note file asynchronously without blocking the caller."""

        def _worker():
            if file_path.suffix.lower() == ".wav":
                try:
                    with wave.open(str(file_path), "rb") as wf:
                        rate = wf.getframerate()
                        channels = wf.getnchannels()
                        raw = wf.readframes(wf.getnframes())
                    samples = np.frombuffer(raw, dtype=np.int16)
                    if channels > 1:
                        samples = samples.reshape(-1, channels)
                    sd.play(samples, samplerate=rate)
                    sd.wait()
                    return
                except Exception:
                    pass

            # Fallback to OS default media player for non-WAV files (e.g. .m4a)
            sys_os = platform.system()
            if sys_os == "Windows":
                subprocess.Popen(["cmd", "/c", "start", "", str(file_path)], shell=False)
            elif sys_os == "Darwin":
                subprocess.Popen(["open", str(file_path)])
            else:
                subprocess.Popen(["xdg-open", str(file_path)])

        threading.Thread(target=_worker, daemon=True).start()
