"""Async WebSocket client (Cloud Relay with exponential backoff) + optional Local LAN server."""

import asyncio
import hmac
import json
import time
from typing import Callable
import websockets
from websockets.server import serve as ws_serve

MAX_MSG_BYTES = 15 * 1024 * 1024


class NetworkBridge:
    """Manages outbound Relay connection and optional local LAN WebSocket server."""

    def __init__(
        self,
        relay_url: str,
        room_id: str,
        secret_token: str,
        enable_lan: bool,
        lan_port: int,
        on_message: Callable[[dict], None],
        on_status: Callable[[str, str], None],
    ):
        self.relay_url = relay_url
        self.room_id = room_id
        self.secret_token = secret_token
        self.enable_lan = enable_lan
        self.lan_port = lan_port
        self.on_message = on_message
        self.on_status = on_status

        self._loop: asyncio.AbstractEventLoop | None = None
        self._relay_ws = None
        self._lan_clients: set = set()
        self._stop_event = asyncio.Event()

    async def send_json(self, payload: dict) -> None:
        raw = json.dumps(payload)
        if self._relay_ws is not None:
            try:
                await self._relay_ws.send(raw)
            except Exception:
                pass
        for client in list(self._lan_clients):
            try:
                await client.send(raw)
            except Exception:
                self._lan_clients.discard(client)

    def send_json_threadsafe(self, payload: dict) -> None:
        if self._loop and not self._loop.is_closed():
            asyncio.run_coroutine_threadsafe(self.send_json(payload), self._loop)

    async def _run_relay_loop(self) -> None:
        if not self.relay_url:
            self.on_status("relay", "Disabled (no RELAY_URL)")
            return

        backoff = 1.0
        while not self._stop_event.is_set():
            try:
                self.on_status("relay", "Connecting...")
                async with websockets.connect(
                    self.relay_url,
                    max_size=MAX_MSG_BYTES,
                    ping_interval=20,
                    ping_timeout=15,
                ) as ws:
                    await ws.send(
                        json.dumps(
                            {
                                "type": "auth",
                                "token": self.secret_token,
                                "room": self.room_id,
                                "role": "host",
                            }
                        )
                    )
                    auth_raw = await asyncio.wait_for(ws.recv(), timeout=8.0)
                    auth_resp = json.loads(auth_raw)
                    if auth_resp.get("type") != "auth_ok":
                        raise PermissionError(auth_resp.get("message", "Auth failed"))

                    self._relay_ws = ws
                    backoff = 1.0
                    self.on_status("relay", "Connected")

                    async for raw in ws:
                        if isinstance(raw, bytes):
                            continue
                        try:
                            msg = json.loads(raw)
                            self.on_message(msg)
                        except json.JSONDecodeError:
                            pass
            except PermissionError as exc:
                self.on_status("relay", f"Auth error: {exc}")
                await asyncio.sleep(10.0)
            except Exception as exc:
                self.on_status("relay", f"Reconnecting ({int(backoff)}s): {type(exc).__name__}")
                await asyncio.sleep(backoff)
                backoff = min(30.0, backoff * 2.0)
            finally:
                self._relay_ws = None

    async def _lan_handler(self, ws) -> None:
        authenticated = False
        try:
            first_raw = await asyncio.wait_for(ws.recv(), timeout=8.0)
            auth_msg = json.loads(first_raw)
            token_ok = hmac.compare_digest(
                str(auth_msg.get("token", "")),
                str(self.secret_token),
            )
            if auth_msg.get("type") == "auth" and token_ok:
                authenticated = True
                self._lan_clients.add(ws)
                await ws.send(json.dumps({"type": "auth_ok", "role": "client", "hostOnline": True}))
                self.on_status("lan", f"Listening :{self.lan_port} ({len(self._lan_clients)} client)")
            else:
                await ws.send(json.dumps({"type": "error", "message": "Unauthorized"}))
                await ws.close(4003, "Unauthorized")
                return

            async for raw in ws:
                if isinstance(raw, bytes):
                    continue
                try:
                    msg = json.loads(raw)
                    if msg.get("type") == "ping":
                        await ws.send(json.dumps({"type": "pong", "ts": msg.get("ts", time.time())}))
                    else:
                        self.on_message(msg)
                except json.JSONDecodeError:
                    pass
        except Exception:
            pass
        finally:
            if authenticated:
                self._lan_clients.discard(ws)
                self.on_status("lan", f"Listening :{self.lan_port} ({len(self._lan_clients)} client)")

    async def _run_lan_server(self) -> None:
        if not self.enable_lan:
            self.on_status("lan", "Disabled")
            return
        try:
            async with ws_serve(
                self._lan_handler,
                "0.0.0.0",
                self.lan_port,
                max_size=MAX_MSG_BYTES,
            ):
                self.on_status("lan", f"Listening :{self.lan_port}")
                await self._stop_event.wait()
        except Exception as exc:
            self.on_status("lan", f"LAN error: {exc}")

    async def run(self) -> None:
        self._loop = asyncio.get_running_loop()
        await asyncio.gather(
            self._run_relay_loop(),
            self._run_lan_server(),
        )

    def stop(self) -> None:
        if self._loop and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._stop_event.set)
