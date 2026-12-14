# S.Connector

Cross-device **Laptop Remote Control**, **Two-Way Text / Clipboard Sync**, and **Two-Way Voice Notes** over the internet (4G/5G/Wi-Fi) or local LAN.

```
[Mobile App (Flutter)]  <-- wss:// -->  [Cloud Relay Server (Node.js)]  <-- wss:// -->  [Laptop Agent (Python)]
```

---

## Project Structure

- `relay_server/` — Lightweight Node.js (`ws`) WebSocket relay with `SECRET_TOKEN` + `ROOM_ID` auth, `15 MB` max payload, `/health` endpoint, `Dockerfile`, and tests.
- `laptop_agent/` — Python desktop agent (`mss`, `Pillow`, `pyautogui`, `pyperclip`, `sounddevice`, `customtkinter`) with cloud relay auto-reconnect, optional local LAN server (`ws://0.0.0.0:8765`), and Windows silent auto-start scripts.
- `mobile_app/` — Dark-mode Flutter app (Android & iOS) with live screen viewer, precision touchpad, keyboard & shortcut bar, system controls, two-way text chat, and voice note recording/playback.

---

## 1. Deploy `relay_server`

### Local Test
```bash
cd relay_server
npm install
npm test
PORT=8080 SECRET_TOKEN=your-strong-secret npm start
```

### Deploy with Docker (Render / Railway / Fly.io / VPS)
1. Push this repository (or the `relay_server/` folder) to your hosting provider.
2. Set environment variables:
   - `PORT=8080` (or the platform's injected `PORT`)
   - `SECRET_TOKEN=<generate-a-long-random-string>`
3. Build & run using `relay_server/Dockerfile`:
   ```bash
   docker build -t s-connector-relay ./relay_server
   docker run -d -p 8080:8080 -e SECRET_TOKEN="your-strong-secret" --name s-connector-relay s-connector-relay
   ```
4. Verify health check at `https://your-relay-domain/health`.
5. Use `wss://your-relay-domain` as your Relay URL in both `laptop_agent` and `mobile_app`.

---

## 2. Setup `laptop_agent` (Windows / macOS)

> **Prerequisites:** Python 3.10+ installed and on PATH.

```bash
cd laptop_agent
python -m venv .venv
```

Activate the virtual environment:
- **Windows (PowerShell):** `.\.venv\Scripts\Activate.ps1`
- **macOS/Linux:** `source .venv/bin/activate`

Install dependencies and configure `.env`:
```bash
pip install -r requirements.txt
cp .env.example .env
```

Edit `laptop_agent/.env`:
```env
RELAY_URL=wss://your-relay-domain
ROOM_ID=my-laptop-room
SECRET_TOKEN=your-strong-secret
ENABLE_LAN_SERVER=true
LOCAL_LAN_PORT=8765
SCREEN_FPS=8
SCREEN_QUALITY=45
SCREEN_MAX_WIDTH=1280
AUTO_PLAY_VOICE_NOTES=false
```

Run the agent:
```bash
python main.py
```

### Windows Silent Auto-Start (Task Scheduler)
To start `laptop_agent` silently in the background whenever you log into Windows:
1. Make sure `.venv` is created and `.env` is configured inside `laptop_agent/`.
2. Run in PowerShell:
   ```powershell
   cd laptop_agent
   .\setup_autostart.ps1
   ```
   This registers a Task Scheduler job (`SConnectorLaptopAgent`) that runs `autostart_windows.vbs` via `wscript.exe` with no console window.

---

## 3. Build & Run `mobile_app` (Flutter)

```bash
cd mobile_app
flutter pub get
flutter run
```

### Build Android Release APK
```bash
cd mobile_app
flutter build apk --release
```
The APK will be output to:
`mobile_app/build/app/outputs/flutter-apk/app-release.apk`

### First-Time Connection in the App
1. Open **Settings** (top-right gear icon or Settings tab).
2. Enter:
   - **Relay URL:** `wss://your-relay-domain` (or `ws://<laptop-lan-ip>:8765` for local Wi-Fi)
   - **Room ID:** Same `ROOM_ID` as `laptop_agent/.env`
   - **Secret Token:** Same `SECRET_TOKEN` as `relay_server` and `laptop_agent/.env`
3. Tap **Save & Connect**. The status pill will show **Laptop Online** when your laptop agent is connected.

---

## Audio & Payload Notes

- Voice notes use **WAV (16 kHz, 16-bit PCM, mono)** on both Flutter (`record` + `audioplayers`) and Python (`sounddevice` + `wave`), ensuring zero-dependency compatibility across Android, iOS, Windows, and macOS.
- WebSocket max payload is **15 MB** (`relay_server` and `laptop_agent`), comfortably supporting high-resolution JPEG screen frames and multi-minute voice notes.
- Incoming mobile voice notes are saved with timestamps in `laptop_agent/received_voice_notes/`.

---

## Security Recommendations

- Always use `wss://` (TLS) when connecting over public internet / 4G / 5G.
- Use a high-entropy `SECRET_TOKEN` (e.g., `openssl rand -hex 32`) and a private `ROOM_ID`.
- Keep `laptop_agent/.env` and `relay_server/.env` out of version control.
