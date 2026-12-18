"""DU UI (dubant) — Zero-config localhost & terminal controller CLI for ESP32 robots."""

from __future__ import annotations

import argparse
import asyncio
import importlib.metadata
import importlib.util
import ipaddress
import os
import platform
import socket
import sys
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

from du_ui.banner import print_banner, scan_spinner

__version__ = "1.1.0"

DEFAULT_WEB_HOST = "127.0.0.1"
DEFAULT_WEB_PORT = 8000
DEFAULT_WS_PORT = 81
DEFAULT_DISCOVERY_TIMEOUT = 3.0
MDNS_SERVICE_TYPE = "_duui._tcp.local."
MDNS_MULTICAST_ADDR = "224.0.0.251"
MDNS_PORT = 5353

REQUIRED_PACKAGES = [
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn"),
    ("websockets", "websockets"),
    ("zeroconf", "zeroconf"),
    ("textual", "textual"),
    ("rich", "rich"),
]


@dataclass
class DiscoveredRobot:
    """Represents a discovered DU UI ESP32 robot on the local network."""

    name: str
    ip: str
    port: int = DEFAULT_WS_PORT
    rssi: Optional[int] = None
    auth_required: Optional[bool] = None
    source: str = "mdns"


# ---------------------------------------------------------------------------
# Console helpers (uses Rich when available, plain stdout fallback otherwise)
# ---------------------------------------------------------------------------


def _get_console() -> Any:
    if importlib.util.find_spec("rich") is not None:
        from rich.console import Console

        return Console()
    return None


def _print(msg: str, style: str = "") -> None:
    console = _get_console()
    if console is not None:
        console.print(msg, style=style or None)
    else:
        print(msg)


def _print_error(msg: str) -> None:
    console = _get_console()
    if console is not None:
        console.print(f"[bold red]Error:[/bold red] {msg}")
    else:
        print(f"Error: {msg}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Discovery & Target Resolution
# ---------------------------------------------------------------------------


async def _discover_robots(timeout: float = DEFAULT_DISCOVERY_TIMEOUT) -> list[DiscoveredRobot]:
    """Discover ESP32 robots via du_ui.discovery, with a lightweight mDNS fallback."""
    try:
        from du_ui.discovery import async_discover_robots  # type: ignore

        results = await async_discover_robots(timeout=timeout)
        robots: list[DiscoveredRobot] = []
        for item in results:
            if isinstance(item, DiscoveredRobot):
                robots.append(item)
            elif isinstance(item, dict):
                robots.append(
                    DiscoveredRobot(
                        name=str(item.get("name", "esp32-robot")),
                        ip=str(item["ip"]),
                        port=int(item.get("port", DEFAULT_WS_PORT)),
                        rssi=item.get("rssi"),
                        auth_required=item.get("auth_required"),
                        source=str(item.get("source", "mdns")),
                    )
                )
            else:
                robots.append(
                    DiscoveredRobot(
                        name=getattr(item, "name", "esp32-robot"),
                        ip=getattr(item, "ip"),
                        port=getattr(item, "port", DEFAULT_WS_PORT),
                        rssi=getattr(item, "rssi", None),
                        auth_required=getattr(item, "auth_required", None),
                        source=getattr(item, "source", "mdns"),
                    )
                )
        return robots
    except ImportError:
        pass

    # Fallback: minimal zeroconf browse if du_ui.discovery isn't present yet
    if importlib.util.find_spec("zeroconf") is None:
        return []

    from zeroconf import ServiceBrowser, ServiceListener, Zeroconf

    found: dict[str, DiscoveredRobot] = {}

    class _Listener(ServiceListener):
        def add_service(self, zc: Zeroconf, type_: str, name: str) -> None:
            info = zc.get_service_info(type_, name)
            if not info or not info.addresses:
                return
            ip = socket.inet_ntoa(info.addresses[0])
            clean_name = name.removesuffix(f".{type_}")
            props = {
                (k.decode() if isinstance(k, bytes) else str(k)): (
                    v.decode() if isinstance(v, bytes) else v
                )
                for k, v in (info.properties or {}).items()
            }
            auth_raw = props.get("auth")
            auth_req = None if auth_raw is None else str(auth_raw).lower() in ("1", "true", "yes")
            found[f"{ip}:{info.port}"] = DiscoveredRobot(
                name=clean_name,
                ip=ip,
                port=info.port or DEFAULT_WS_PORT,
                auth_required=auth_req,
                source="mdns",
            )

        def remove_service(self, zc: Zeroconf, type_: str, name: str) -> None:
            pass

        def update_service(self, zc: Zeroconf, type_: str, name: str) -> None:
            self.add_service(zc, type_, name)

    zc = Zeroconf()
    try:
        ServiceBrowser(zc, MDNS_SERVICE_TYPE, _Listener())
        await asyncio.sleep(timeout)
    finally:
        zc.close()

    return list(found.values())


def _select_robot(robots: list[DiscoveredRobot]) -> Optional[DiscoveredRobot]:
    """Select a robot interactively when multiple robots are found."""
    if not robots:
        return None
    if len(robots) == 1:
        return robots[0]

    _print("\nMultiple DU UI robots found on the network:\n")
    for idx, bot in enumerate(robots, start=1):
        auth_label = "PIN" if bot.auth_required else "Open"
        rssi_label = f"{bot.rssi} dBm" if bot.rssi is not None else "N/A"
        _print(f"  [{idx}] {bot.name} ({bot.ip}:{bot.port}) | RSSI: {rssi_label} | Auth: {auth_label}")

    while True:
        try:
            choice = input(f"\nSelect robot [1-{len(robots)}] (q to cancel): ").strip()
        except (EOFError, KeyboardInterrupt):
            return None
        if choice.lower() in ("q", "quit", "exit"):
            return None
        if choice.isdigit() and 1 <= int(choice) <= len(robots):
            return robots[int(choice) - 1]
        _print("Invalid selection. Enter a number from the list.")


# ---------------------------------------------------------------------------
# Subcommands: scan, doctor, help
# ---------------------------------------------------------------------------


def cmd_scan(args: argparse.Namespace) -> int:
    """Scan local Wi-Fi for active DU UI ESP32 robots."""
    console = _get_console()
    print_banner(console, "Wi-Fi Robot Scanner")
    with scan_spinner(console, f"Scanning for DU UI robots ({MDNS_SERVICE_TYPE}, timeout={args.timeout:.1f}s)..."):
        robots = asyncio.run(_discover_robots(timeout=args.timeout))

    if not robots:
        _print(
            "\nNo DU UI ESP32 robots found.\n"
            "Tips:\n"
            "  - Ensure your ESP32 and laptop are on the same Wi-Fi subnet.\n"
            "  - Run `dubant doctor` to check mDNS multicast & firewall rules.\n"
            "  - Bypass mDNS with `dubant --ip <ESP32_IP>`."
        )
        return 1

    console = _get_console()
    if console is not None:
        from rich.table import Table

        table = Table(title="Active DU UI ESP32 Robots", show_lines=False)
        table.add_column("Robot Name", style="bold cyan")
        table.add_column("IP Address", style="green")
        table.add_column("WS Port", justify="right")
        table.add_column("RSSI", justify="right")
        table.add_column("Auth", justify="center")
        table.add_column("Discovery", style="dim")

        for bot in robots:
            rssi = f"{bot.rssi} dBm" if bot.rssi is not None else "—"
            if bot.auth_required is True:
                auth = "[yellow]PIN Required[/yellow]"
            elif bot.auth_required is False:
                auth = "[green]Open[/green]"
            else:
                auth = "[dim]Unknown[/dim]"
            table.add_row(bot.name, bot.ip, str(bot.port), rssi, auth, bot.source)

        console.print(table)
    else:
        for bot in robots:
            rssi = f"{bot.rssi} dBm" if bot.rssi is not None else "N/A"
            auth = "PIN" if bot.auth_required else ("Open" if bot.auth_required is False else "Unknown")
            print(f"- {bot.name:20s} {bot.ip}:{bot.port}  RSSI={rssi}  Auth={auth}  ({bot.source})")

    return 0


def _get_local_ipv4() -> Optional[str]:
    """Determine the primary outbound local IPv4 address without sending traffic."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return None
    finally:
        sock.close()


def _check_port_available(host: str, port: int) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def _check_mdns_multicast() -> tuple[bool, str]:
    """Verify UDP multicast socket setup for mDNS (224.0.0.251:5353)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, "SO_REUSEPORT"):
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
            except OSError:
                pass
        sock.bind(("", MDNS_PORT))
        mreq = socket.inet_aton(MDNS_MULTICAST_ADDR) + socket.inet_aton("0.0.0.0")
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        return True, f"Joined multicast group {MDNS_MULTICAST_ADDR}:{MDNS_PORT}"
    except OSError as exc:
        return False, f"Multicast check failed ({exc})"
    finally:
        sock.close()


def cmd_doctor(args: argparse.Namespace) -> int:
    """Diagnose Python dependencies, mDNS multicast, network, and local port health."""
    print_banner(_get_console(), "Environment & Network Diagnostics")
    checks: list[tuple[str, bool, str]] = []

    # 1. Python version
    py_ok = sys.version_info >= (3, 9)
    checks.append(
        (
            "Python Version",
            py_ok,
            f"{platform.python_version()} ({'OK >= 3.9' if py_ok else 'Requires >= 3.9'})",
        )
    )

    # 2. Required dependencies
    for dist_name, import_name in REQUIRED_PACKAGES:
        spec = importlib.util.find_spec(import_name)
        if spec is not None:
            try:
                ver = importlib.metadata.version(dist_name)
            except importlib.metadata.PackageNotFoundError:
                ver = "installed"
            checks.append((f"Package: {dist_name}", True, ver))
        else:
            checks.append((f"Package: {dist_name}", False, f"Missing (pip install {dist_name})"))

    # 3. Local IPv4 & subnet
    local_ip = _get_local_ipv4()
    if local_ip:
        try:
            net = ipaddress.IPv4Network(f"{local_ip}/24", strict=False)
            checks.append(("Local Wi-Fi/LAN IP", True, f"{local_ip} (subnet {net})"))
        except ValueError:
            checks.append(("Local Wi-Fi/LAN IP", True, local_ip))
    else:
        checks.append(("Local Wi-Fi/LAN IP", False, "No active outbound IPv4 interface detected"))

    # 4. mDNS multicast health
    mdns_ok, mdns_detail = _check_mdns_multicast()
    checks.append(("mDNS Multicast (UDP 5353)", mdns_ok, mdns_detail))

    # 5. Localhost Web UI port
    port_ok = _check_port_available(DEFAULT_WEB_HOST, args.port)
    checks.append(
        (
            f"Localhost Port {DEFAULT_WEB_HOST}:{args.port}",
            port_ok,
            "Available" if port_ok else f"Port {args.port} is already in use (use --port <PORT>)",
        )
    )

    # Render report
    console = _get_console()
    all_ok = all(ok for _, ok, _ in checks)

    if console is not None:
        from rich.table import Table

        table = Table(title="dubant doctor — Environment & Network Diagnostics")
        table.add_column("Check", style="bold")
        table.add_column("Status", justify="center")
        table.add_column("Details")

        for label, ok, detail in checks:
            status = "[bold green]PASS[/bold green]" if ok else "[bold red]FAIL[/bold red]"
            table.add_row(label, status, detail)

        console.print(table)
    else:
        print("=== dubant doctor ===")
        for label, ok, detail in checks:
            status = "PASS" if ok else "FAIL"
            print(f"[{status}] {label}: {detail}")

    if not all_ok:
        _print(
            "\nTroubleshooting:\n"
            "  - Missing packages: run `pip install du-ui`\n"
            "  - mDNS blocked: allow UDP port 5353 in your firewall, or connect via `dubant --ip <ESP32_IP>`"
        )
        return 1

    _print("\nAll checks passed. Ready to connect with `dubant`!")
    return 0


def cmd_help(_: argparse.Namespace) -> int:
    """Display full CLI usage guide, keyboard shortcuts, and JSON protocol specs."""
    help_text = f"""DU UI (dubant) v{__version__} — Zero-Config ESP32 Robot Controller

COMMANDS
  dubant                     Auto-discover ESP32 robot & open localhost:8000 Web UI
  dubant scan                List active DU UI ESP32 robots on Wi-Fi (IP, RSSI, Auth)
  dubant doctor              Diagnose dependencies, mDNS multicast, & local port health
  dubant help                Show this full usage guide, shortcuts, & protocol specs

FLAGS
  --tui                      Launch terminal-native Textual UI instead of browser
  --ip <IP>                  Connect directly to a known ESP32 IP (bypasses mDNS)
  --ws-port <PORT>           ESP32 WebSocket port (default: {DEFAULT_WS_PORT})
  --pin <TOKEN>              Authenticate automatically with a PIN-protected robot
  --port <PORT>              Localhost Web UI port (default: {DEFAULT_WEB_PORT})
  --record <FILE>            Log joystick commands & telemetry to a timestamped CSV
  --no-browser               Start Web UI server without opening a browser tab
  --timeout <SEC>            Discovery timeout in seconds (default: {DEFAULT_DISCOVERY_TIMEOUT})
  -V, --version              Show dubant version

WEB & TUI KEYBOARD SHORTCUTS
  W / Up Arrow               Drive Forward (Y = +1.0)
  S / Down Arrow             Drive Backward (Y = -1.0)
  A / Left Arrow             Turn Left (X = -1.0)
  D / Right Arrow            Turn Right (X = +1.0)
  Spacebar                   Emergency Stop (zeros all joysticks)
  Q / Ctrl+C                 Quit dubant (triggers ESP32 failsafe stop)

JSON PROTOCOL (proto: "1.0", WebSocket port 81)
  Client -> ESP32 (Auth):      {{"type": "auth", "token": "4829"}}
  ESP32  -> Client (Auth OK):  {{"type": "auth_ok"}} | {{"type": "auth_fail"}} | {{"type": "auth_required"}}
  ESP32  -> Client (Manifest): {{"type": "manifest", "proto": "1.0", "robot_name": "...", "controls": [...]}}
  Client -> ESP32 (Command):   {{"type": "cmd", "id": "drive", "x": 0.0, "y": 1.0}}
  ESP32  -> Client (Telemetry):{{"type": "telemetry", "id": "bat", "label": "Battery", "val": 11.8, "unit": "V"}}
  ESP32  -> Client (Log):      {{"type": "log", "msg": "Motor armed"}}
"""
    console = _get_console()
    if console is not None:
        from rich.panel import Panel

        console.print(Panel.fit(help_text.rstrip(), title="dubant help", border_style="cyan"))
    else:
        print(help_text)
    return 0


# ---------------------------------------------------------------------------
# Runtime Launchers (Web Dashboard & Textual TUI)
# ---------------------------------------------------------------------------


def _validate_pin(pin: Optional[str]) -> Optional[str]:
    if pin is None:
        return None
    cleaned = pin.strip()
    if not (4 <= len(cleaned) <= 8):
        _print_error("--pin must be 4 to 8 characters (matching ESP32 ui.setAuthToken).")
        sys.exit(2)
    return cleaned


def _launch_tui(robot: DiscoveredRobot, pin: Optional[str], record_path: Optional[Path]) -> int:
    try:
        from du_ui.tui import run_tui  # type: ignore
    except ImportError as exc:
        _print_error(f"Textual TUI module is not available ({exc}).")
        return 1

    ws_url = f"ws://{robot.ip}:{robot.port}"
    _print(f"Launching Textual TUI for {robot.name} ({ws_url})...")
    run_tui(
        ws_url=ws_url,
        pin=pin,
        record_path=str(record_path) if record_path else None,
    )
    return 0


def _launch_web_ui(
    robot: DiscoveredRobot,
    pin: Optional[str],
    web_port: int,
    record_path: Optional[Path],
    open_browser: bool,
) -> int:
    try:
        from du_ui.bridge import create_app  # type: ignore
        import uvicorn
    except ImportError as exc:
        _print_error(f"Web bridge dependencies are missing ({exc}). Run `dubant doctor`.")
        return 1

    url = f"http://{DEFAULT_WEB_HOST}:{web_port}"
    ws_url = f"ws://{robot.ip}:{robot.port}"
    _print(f"Connected target: {robot.name} ({ws_url})")
    _print(f"Starting DU UI Web Dashboard at {url} (bound strictly to {DEFAULT_WEB_HOST})")
    if record_path:
        _print(f"Recording commands & telemetry to: {record_path}")

    app = create_app(
        ws_url=ws_url,
        pin=pin,
        record_path=str(record_path) if record_path else None,
    )

    if open_browser:
        webbrowser.open(url)

    uvicorn.run(app, host=DEFAULT_WEB_HOST, port=web_port, log_level="warning")
    return 0


def cmd_connect(args: argparse.Namespace) -> int:
    """Discover or directly connect to an ESP32 robot and launch Web UI or TUI."""
    console = _get_console()
    print_banner(console)
    pin = _validate_pin(args.pin)
    record_path = Path(args.record).expanduser().resolve() if args.record else None

    if args.ip:
        try:
            ipaddress.ip_address(args.ip)
        except ValueError:
            _print_error(f"Invalid IP address: {args.ip}")
            return 2
        robot = DiscoveredRobot(
            name=args.ip,
            ip=args.ip,
            port=args.ws_port,
            source="direct-ip",
        )
    else:
        with scan_spinner(console, f"Discovering DU UI ESP32 robots (timeout={args.timeout:.1f}s)..."):
            robots = asyncio.run(_discover_robots(timeout=args.timeout))
        if not robots:
            _print_error(
                "No DU UI robots found on Wi-Fi. "
                "Try `dubant scan`, `dubant doctor`, or `dubant --ip <ESP32_IP>`."
            )
            return 1
        robot = _select_robot(robots)
        if robot is None:
            _print("Cancelled.")
            return 0

    if args.tui:
        return _launch_tui(robot, pin=pin, record_path=record_path)

    return _launch_web_ui(
        robot,
        pin=pin,
        web_port=args.port,
        record_path=record_path,
        open_browser=not args.no_browser,
    )


# ---------------------------------------------------------------------------
# Argument Parser & Entrypoint
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level ArgumentParser for the `dubant` CLI."""
    parser = argparse.ArgumentParser(
        prog="dubant",
        description="DU UI (dubant) — Zero-config localhost & terminal controller for ESP32 robots",
        add_help=False,
    )

    parser.add_argument("-h", "--help", action="store_true", help="Show help and protocol reference")
    parser.add_argument("-V", "--version", action="version", version=f"dubant {__version__}")

    # Connection & runtime flags (apply to default connect mode as well as doctor/scan)
    parser.add_argument("--tui", action="store_true", help="Launch Textual terminal UI")
    parser.add_argument("--ip", type=str, default=None, help="Direct ESP32 IP address (bypasses mDNS)")
    parser.add_argument(
        "--ws-port",
        type=int,
        default=DEFAULT_WS_PORT,
        help=f"ESP32 WebSocket port (default: {DEFAULT_WS_PORT})",
    )
    parser.add_argument("--pin", type=str, default=None, help="4-to-8 digit session PIN/token")
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_WEB_PORT,
        help=f"Localhost web UI port (default: {DEFAULT_WEB_PORT})",
    )
    parser.add_argument("--record", type=str, default=None, help="Record commands & telemetry to CSV")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open the web browser")
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_DISCOVERY_TIMEOUT,
        help=f"Discovery timeout in seconds (default: {DEFAULT_DISCOVERY_TIMEOUT})",
    )

    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("scan", help="List active DU UI ESP32 robots on Wi-Fi")
    subparsers.add_parser("doctor", help="Diagnose firewall, mDNS multicast, and dependencies")
    subparsers.add_parser("help", help="Display full CLI usage guide and protocol specs")

    return parser


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entrypoint registered as `dubant`."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.help or args.command == "help":
        return cmd_help(args)

    handlers: dict[str, Callable[[argparse.Namespace], int]] = {
        "scan": cmd_scan,
        "doctor": cmd_doctor,
    }

    try:
        if args.command in handlers:
            return handlers[args.command](args)
        return cmd_connect(args)
    except KeyboardInterrupt:
        _print("\nDisconnected.")
        return 130


if __name__ == "__main__":
    sys.exit(main())

