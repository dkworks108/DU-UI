"""FastAPI + Async WebSocket relay and CSV telemetry recorder for DU UI."""

from __future__ import annotations

import asyncio
import contextlib
import csv
import json
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

import websockets
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

STATIC_DIR = Path(__file__).parent / "static"


def create_app(
    ws_url: str,
    pin: Optional[str] = None,
    record_path: Optional[str] = None,
) -> FastAPI:
    """Create the localhost FastAPI app bridging browser clients to the ESP32 WebSocket."""
    browser_clients: set[WebSocket] = set()
    robot_socket: Any = None
    cached_manifest: Optional[str] = None
    auth_state: str = "pending"  # "pending" | "ok" | "required" | "fail"
    robot_connected: bool = False

    csv_file = None
    csv_writer = None
    if record_path:
        record_p = Path(record_path)
        record_p.parent.mkdir(parents=True, exist_ok=True)
        csv_file = open(record_p, "w", newline="", encoding="utf-8")
        csv_writer = csv.writer(csv_file)
        csv_writer.writerow(["timestamp", "direction", "type", "id", "payload"])
        csv_file.flush()

    def log_packet(direction: str, raw: str) -> None:
        if not csv_writer or not csv_file:
            return
        try:
            obj = json.loads(raw)
            msg_type = obj.get("type", "")
            if msg_type == "ping":
                return
            csv_writer.writerow(
                [f"{time.time():.3f}", direction, msg_type, obj.get("id", ""), raw]
            )
            csv_file.flush()
        except Exception:
            pass

    async def broadcast(raw_msg: str) -> None:
        for client in list(browser_clients):
            try:
                await client.send_text(raw_msg)
            except Exception:
                browser_clients.discard(client)

    async def robot_loop() -> None:
        nonlocal robot_socket, cached_manifest, auth_state, robot_connected
        while True:
            try:
                async with websockets.connect(ws_url, ping_interval=None) as ws:
                    robot_socket = ws
                    robot_connected = True
                    await broadcast(json.dumps({"type": "bridge_status", "connected": True}))

                    if pin:
                        await ws.send(json.dumps({"type": "auth", "token": pin}))

                    async for raw_msg in ws:
                        if isinstance(raw_msg, bytes):
                            raw_msg = raw_msg.decode("utf-8", errors="replace")
                        log_packet("RX", raw_msg)
                        try:
                            data = json.loads(raw_msg)
                        except json.JSONDecodeError:
                            continue

                        msg_type = data.get("type")
                        if msg_type == "manifest":
                            cached_manifest = raw_msg
                            auth_state = "ok"
                        elif msg_type == "auth_ok":
                            auth_state = "ok"
                        elif msg_type == "auth_required":
                            auth_state = "required"
                        elif msg_type == "auth_fail":
                            auth_state = "fail"

                        await broadcast(raw_msg)
            except asyncio.CancelledError:
                raise
            except Exception:
                robot_socket = None
                if robot_connected:
                    robot_connected = False
                    await broadcast(json.dumps({"type": "bridge_status", "connected": False}))
                await asyncio.sleep(1.5)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        task = asyncio.create_task(robot_loop())
        try:
            yield
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            if csv_file:
                csv_file.close()

    app = FastAPI(title="DU UI Bridge", lifespan=lifespan)

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "robot_connected": robot_connected,
            "auth_state": auth_state,
            "has_manifest": cached_manifest is not None,
        }

    @app.websocket("/ws/browser")
    async def browser_ws(ws: WebSocket) -> None:
        await ws.accept()
        browser_clients.add(ws)
        await ws.send_text(json.dumps({"type": "bridge_status", "connected": robot_connected}))

        if cached_manifest:
            await ws.send_text(cached_manifest)
        elif auth_state == "fail":
            await ws.send_text(json.dumps({"type": "auth_fail"}))
        elif auth_state == "required":
            await ws.send_text(json.dumps({"type": "auth_required"}))

        try:
            while True:
                msg = await ws.receive_text()
                log_packet("TX", msg)
                if robot_socket is not None:
                    await robot_socket.send(msg)
        except WebSocketDisconnect:
            browser_clients.discard(ws)

    return app

