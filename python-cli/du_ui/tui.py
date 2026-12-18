"""Textual terminal UI (`dubant --tui`) for headless SSH / terminal robot control."""

from __future__ import annotations

import asyncio
import csv
import json
import time
from pathlib import Path
from typing import Any, Optional

import websockets
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Footer, Header, Input, Label, RichLog, Static, Switch

from du_ui.banner import ALERT_COLORS, GRADIENT_COLORS

try:
    from textual_pyfiglet import FigletWidget  # type: ignore
except ImportError:
    FigletWidget = None  # type: ignore


class RobotTUI(App):
    """Terminal-native DU UI controller for ESP32 robots."""

    CSS = """
    Screen {
        background: #0d1117;
        color: #e6edf3;
    }
    #figlet-header {
        height: 4;
        padding: 0 2;
        background: #0d1117;
        color: #00f5ff;
    }
    #figlet-header.alert {
        color: #ff006e;
    }
    #status-bar {
        height: 3;
        padding: 0 2;
        background: #161b22;
        border-bottom: solid #30363d;
        content-align: left middle;
    }
    #pin-bar {
        height: auto;
        padding: 1 2;
        background: #1f242d;
        border-bottom: solid #d29922;
        display: none;
    }
    #pin-bar.visible {
        display: block;
    }
    #pin-input {
        width: 24;
        margin-right: 1;
    }
    #main-grid {
        height: 1fr;
        padding: 1;
    }
    #controls-pane {
        width: 2fr;
        border: solid #30363d;
        padding: 1;
        margin-right: 1;
    }
    #right-pane {
        width: 1fr;
    }
    #telemetry-pane {
        height: 1fr;
        border: solid #30363d;
        padding: 1;
        margin-bottom: 1;
    }
    #log-pane {
        height: 1fr;
        border: solid #30363d;
        padding: 1;
    }
    .section-title {
        text-style: bold;
        color: #58a6ff;
        margin-bottom: 1;
    }
    .control-card {
        border: round #30363d;
        padding: 1;
        margin-bottom: 1;
        height: auto;
    }
    .slider-row {
        height: auto;
        align: left middle;
    }
    .slider-btn {
        min-width: 5;
        margin: 0 1;
    }
    .telem-row {
        margin-bottom: 0;
    }
    """

    BINDINGS = [
        Binding("w", "drive(0, 1)", "Forward", show=True),
        Binding("up", "drive(0, 1)", "Forward", show=False),
        Binding("s", "drive(0, -1)", "Backward", show=True),
        Binding("down", "drive(0, -1)", "Backward", show=False),
        Binding("a", "drive(-1, 0)", "Left", show=True),
        Binding("left", "drive(-1, 0)", "Left", show=False),
        Binding("d", "drive(1, 0)", "Right", show=True),
        Binding("right", "drive(1, 0)", "Right", show=False),
        Binding("space", "estop", "E-STOP", show=True),
        Binding("q", "quit", "Quit", show=True),
    ]

    def __init__(
        self,
        robot_ws_url: str,
        pin: Optional[str] = None,
        record_path: Optional[str] = None,
    ) -> None:
        super().__init__()
        self.robot_ws_url = robot_ws_url
        self.pin = pin
        self.record_path = record_path
        self._ws: Any = None
        self._authed = False
        self._manifest: dict[str, Any] = {}
        self._joystick_ids: list[str] = []
        self._joy_state: dict[str, tuple[float, float]] = {}
        self._slider_state: dict[str, dict[str, float]] = {}
        self._telemetry_widgets: dict[str, Static] = {}
        self._csv_file = None
        self._csv_writer = None

        if self.record_path:
            p = Path(self.record_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            self._csv_file = open(p, "w", newline="", encoding="utf-8")
            self._csv_writer = csv.writer(self._csv_file)
            self._csv_writer.writerow(["timestamp", "direction", "type", "id", "payload"])

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        if FigletWidget is not None:
            yield FigletWidget(
                "DU UI",
                font="slant",
                colors=GRADIENT_COLORS,
                animate=True,
                fps=8,
                id="figlet-header",
            )
        else:
            yield Static("[bold cyan]DU UI[/bold cyan]", id="figlet-header")
        yield Static(f"Connecting to {self.robot_ws_url}...", id="status-bar")
        with Container(id="pin-bar"):
            yield Label("Robot requires a 4-8 digit PIN:")
            with Horizontal():
                yield Input(placeholder="Enter PIN", password=True, id="pin-input")
                yield Button("Authenticate", variant="warning", id="pin-submit")
        with Horizontal(id="main-grid"):
            with VerticalScroll(id="controls-pane"):
                yield Static("Controls", classes="section-title")
                yield Static("Waiting for robot manifest...", id="controls-placeholder")
            with Vertical(id="right-pane"):
                with VerticalScroll(id="telemetry-pane"):
                    yield Static("Telemetry", classes="section-title")
                    yield Vertical(id="telemetry-list")
                with Vertical(id="log-pane"):
                    yield Static("Console Logs", classes="section-title")
                    yield RichLog(id="console-log", highlight=True, markup=True)
        yield Footer()

    def on_mount(self) -> None:
        self.run_worker(self._ws_loop(), exclusive=True)
        self.set_interval(0.2, self._heartbeat_tick)

    def on_unmount(self) -> None:
        if self._csv_file:
            self._csv_file.close()
            self._csv_file = None

    def _log_csv(self, direction: str, raw: str) -> None:
        if not self._csv_writer or not self._csv_file:
            return
        try:
            obj = json.loads(raw)
            msg_type = obj.get("type", "")
            if msg_type == "ping":
                return
            self._csv_writer.writerow(
                [f"{time.time():.3f}", direction, msg_type, obj.get("id", ""), raw]
            )
            self._csv_file.flush()
        except Exception:
            pass

    def _log_ui(self, message: str) -> None:
        self.query_one("#console-log", RichLog).write(message)

    def _set_status(self, text: str) -> None:
        self.query_one("#status-bar", Static).update(text)

    def _set_header_alert(self, alert: bool) -> None:
        try:
            hdr = self.query_one("#figlet-header")
            if alert:
                hdr.add_class("alert")
                if FigletWidget is not None and isinstance(hdr, FigletWidget):
                    hdr.set_colors(ALERT_COLORS)
            else:
                hdr.remove_class("alert")
                if FigletWidget is not None and isinstance(hdr, FigletWidget):
                    hdr.set_colors(GRADIENT_COLORS)
        except Exception:
            pass

    async def _send_json(self, payload: dict[str, Any]) -> None:
        if self._ws is None:
            return
        raw = json.dumps(payload)
        self._log_csv("TX", raw)
        try:
            await self._ws.send(raw)
        except Exception:
            pass

    async def _heartbeat_tick(self) -> None:
        if self._ws is None or not self._authed:
            return
        if self._joystick_ids:
            jid = self._joystick_ids[0]
            x, y = self._joy_state.get(jid, (0.0, 0.0))
            await self._send_json({"type": "cmd", "id": jid, "x": x, "y": y})
        else:
            await self._send_json({"type": "ping"})

    async def _ws_loop(self) -> None:
        while True:
            try:
                async with websockets.connect(self.robot_ws_url, ping_interval=None) as ws:
                    self._ws = ws
                    self._authed = False
                    self._set_header_alert(False)
                    self._set_status(f"[green]Connected[/green] to {self.robot_ws_url}")
                    self._log_ui(f"[green]WebSocket connected:[/green] {self.robot_ws_url}")

                    if self.pin:
                        await self._send_json({"type": "auth", "token": self.pin})

                    async for raw_msg in ws:
                        if isinstance(raw_msg, bytes):
                            raw_msg = raw_msg.decode("utf-8", errors="replace")
                        self._log_csv("RX", raw_msg)
                        await self._handle_message(raw_msg)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self._ws = None
                self._authed = False
                self._set_header_alert(True)
                self._set_status(f"[red]Disconnected[/red] ({exc}) — retrying...")
                await asyncio.sleep(1.5)

    async def _handle_message(self, raw_msg: str) -> None:
        try:
            data = json.loads(raw_msg)
        except json.JSONDecodeError:
            return

        msg_type = data.get("type")
        if msg_type == "auth_required":
            self.query_one("#pin-bar").add_class("visible")
            self._set_status(f"[yellow]PIN Required[/yellow] — {self.robot_ws_url}")
            self._log_ui("[yellow]Robot requested PIN authentication.[/yellow]")
        elif msg_type == "auth_fail":
            self._set_header_alert(True)
            self.query_one("#pin-bar").add_class("visible")
            self._log_ui("[red]Authentication failed. Check PIN and try again.[/red]")
        elif msg_type == "auth_ok":
            self._authed = True
            self._set_header_alert(False)
            self.query_one("#pin-bar").remove_class("visible")
            self._log_ui("[green]Authenticated successfully.[/green]")
        elif msg_type == "manifest":
            self._authed = True
            self.query_one("#pin-bar").remove_class("visible")
            self._manifest = data
            robot_name = data.get("robot_name", "ESP32 Robot")
            self._set_status(f"[bold green]● {robot_name}[/bold green] ({self.robot_ws_url})")
            await self._render_manifest(data)
        elif msg_type == "telemetry":
            await self._update_telemetry(data)
        elif msg_type == "log":
            self._log_ui(f"[cyan][ESP32][/cyan] {data.get('msg', '')}")

    async def _render_manifest(self, manifest: dict[str, Any]) -> None:
        pane = self.query_one("#controls-pane", VerticalScroll)
        for child in list(pane.children)[1:]:
            await child.remove()

        self._joystick_ids.clear()
        self._joy_state.clear()
        self._slider_state.clear()

        controls = manifest.get("controls", [])
        if not controls:
            await pane.mount(Static("No controls defined in robot manifest."))
            return

        for ctrl in controls:
            cid = str(ctrl.get("id", ""))
            kind = str(ctrl.get("kind", ""))
            label = str(ctrl.get("label", cid))

            if kind == "joystick":
                self._joystick_ids.append(cid)
                self._joy_state[cid] = (0.0, 0.0)
                card = Vertical(
                    Static(f"[bold]{label}[/bold] (WASD / Arrows, Space = Stop)"),
                    Static("X: 0.00  Y: 0.00", id=f"joy-readout-{cid}"),
                    classes="control-card",
                )
                await pane.mount(card)
            elif kind == "slider":
                min_v = float(ctrl.get("min", 0.0))
                max_v = float(ctrl.get("max", 100.0))
                val_v = float(ctrl.get("val", min_v))
                step_v = float(ctrl.get("step", max((max_v - min_v) / 20.0, 0.1)))
                self._slider_state[cid] = {
                    "min": min_v,
                    "max": max_v,
                    "val": val_v,
                    "step": step_v,
                }
                card = Vertical(
                    Static(f"[bold]{label}[/bold] ({min_v:g} .. {max_v:g})"),
                    Horizontal(
                        Button("-", id=f"slider-dec-{cid}", classes="slider-btn"),
                        Static(f" {val_v:.2f} ", id=f"slider-val-{cid}"),
                        Button("+", id=f"slider-inc-{cid}", classes="slider-btn"),
                        classes="slider-row",
                    ),
                    classes="control-card",
                )
                await pane.mount(card)
            elif kind == "button":
                card = Vertical(
                    Button(label, id=f"btn-{cid}", variant="primary"),
                    classes="control-card",
                )
                await pane.mount(card)
            elif kind == "toggle":
                val = bool(ctrl.get("val", False))
                card = Horizontal(
                    Static(f"[bold]{label}[/bold]  "),
                    Switch(value=val, id=f"toggle-{cid}"),
                    classes="control-card",
                )
                await pane.mount(card)

    async def _update_telemetry(self, data: dict[str, Any]) -> None:
        tid = str(data.get("id", "unknown"))
        label = str(data.get("label", tid))
        val = data.get("val", "")
        unit = str(data.get("unit", ""))
        text = f"[bold]{label}:[/bold] {val} {unit}".strip()

        if tid in self._telemetry_widgets:
            self._telemetry_widgets[tid].update(text)
        else:
            widget = Static(text, classes="telem-row")
            self._telemetry_widgets[tid] = widget
            await self.query_one("#telemetry-list", Vertical).mount(widget)

    async def action_drive(self, x: float, y: float) -> None:
        if not self._joystick_ids:
            return
        jid = self._joystick_ids[0]
        self._joy_state[jid] = (float(x), float(y))
        try:
            self.query_one(f"#joy-readout-{jid}", Static).update(f"X: {x:+.2f}  Y: {y:+.2f}")
        except Exception:
            pass
        await self._send_json({"type": "cmd", "id": jid, "x": x, "y": y})

    async def action_estop(self) -> None:
        self._set_header_alert(True)
        for jid in self._joystick_ids:
            self._joy_state[jid] = (0.0, 0.0)
            try:
                self.query_one(f"#joy-readout-{jid}", Static).update("X: +0.00  Y: +0.00 [red](STOP)[/red]")
            except Exception:
                pass
            await self._send_json({"type": "cmd", "id": jid, "x": 0.0, "y": 0.0})
        self._log_ui("[bold red]E-STOP triggered![/bold red]")

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "pin-submit":
            pin_val = self.query_one("#pin-input", Input).value.strip()
            if pin_val:
                self.pin = pin_val
                await self._send_json({"type": "auth", "token": pin_val})
            return

        if bid.startswith("btn-"):
            cid = bid.removeprefix("btn-")
            await self._send_json({"type": "cmd", "id": cid})
            return

        if bid.startswith("slider-dec-") or bid.startswith("slider-inc-"):
            is_inc = bid.startswith("slider-inc-")
            cid = bid.removeprefix("slider-inc-" if is_inc else "slider-dec-")
            st = self._slider_state.get(cid)
            if not st:
                return
            delta = st["step"] if is_inc else -st["step"]
            new_val = max(st["min"], min(st["max"], st["val"] + delta))
            st["val"] = new_val
            self.query_one(f"#slider-val-{cid}", Static).update(f" {new_val:.2f} ")
            await self._send_json({"type": "cmd", "id": cid, "val": round(new_val, 4)})

    async def on_switch_changed(self, event: Switch.Changed) -> None:
        sid = event.switch.id or ""
        if sid.startswith("toggle-"):
            cid = sid.removeprefix("toggle-")
            await self._send_json({"type": "cmd", "id": cid, "val": bool(event.value)})


def run_tui(
    ws_url: str,
    pin: Optional[str] = None,
    record_path: Optional[str] = None,
) -> None:
    """Launch the Textual TUI for the given ESP32 WebSocket URL."""
    RobotTUI(ws_url, pin=pin, record_path=record_path).run()

