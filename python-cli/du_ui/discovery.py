"""mDNS (_duui._tcp.local.) and /24 subnet fallback discovery for ESP32 DU UI robots."""

from __future__ import annotations

import asyncio
import socket
import time
from dataclasses import dataclass
from typing import Optional

from zeroconf import ServiceBrowser, ServiceListener, Zeroconf

MDNS_SERVICE_TYPE = "_duui._tcp.local."
DEFAULT_WS_PORT = 81


@dataclass
class DiscoveredRobot:
    """Represents a discovered DU UI ESP32 robot on the local network."""

    name: str
    ip: str
    port: int = DEFAULT_WS_PORT
    auth_required: bool = False
    rssi: Optional[int] = None
    source: str = "mdns"

    @property
    def ws_url(self) -> str:
        return f"ws://{self.ip}:{self.port}"


class _DUListener(ServiceListener):
    def __init__(self) -> None:
        self.robots: dict[str, DiscoveredRobot] = {}

    def add_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        info = zc.get_service_info(type_, name)
        if not info or not info.addresses:
            return
        ip = socket.inet_ntoa(info.addresses[0])
        clean_name = name.removesuffix(f".{type_}")
        props = {
            (k.decode("utf-8", errors="ignore") if isinstance(k, bytes) else str(k)): (
                v.decode("utf-8", errors="ignore") if isinstance(v, bytes) else str(v)
            )
            for k, v in (info.properties or {}).items()
            if v is not None
        }
        rssi_val: Optional[int] = None
        if "rssi" in props:
            try:
                rssi_val = int(props["rssi"])
            except ValueError:
                rssi_val = None

        self.robots[clean_name] = DiscoveredRobot(
            name=clean_name,
            ip=ip,
            port=info.port or DEFAULT_WS_PORT,
            auth_required=props.get("auth", "0").lower() in ("1", "true", "yes"),
            rssi=rssi_val,
            source="mdns",
        )

    def remove_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        pass

    def update_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        self.add_service(zc, type_, name)


def _get_local_ip() -> Optional[str]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return None
    finally:
        sock.close()


async def _scan_subnet(port: int = DEFAULT_WS_PORT) -> list[DiscoveredRobot]:
    """Fast async /24 subnet TCP port-81 scan fallback when mDNS is blocked."""
    local_ip = _get_local_ip()
    if not local_ip:
        return []
    prefix = ".".join(local_ip.split(".")[:3])
    sem = asyncio.Semaphore(64)
    found: list[DiscoveredRobot] = []

    async def probe(ip: str) -> None:
        async with sem:
            try:
                _, writer = await asyncio.wait_for(
                    asyncio.open_connection(ip, port), timeout=0.35
                )
                writer.close()
                await writer.wait_closed()
                found.append(
                    DiscoveredRobot(
                        name=f"esp32-{ip.split('.')[-1]}",
                        ip=ip,
                        port=port,
                        source="subnet-scan",
                    )
                )
            except Exception:
                pass

    targets = [f"{prefix}.{i}" for i in range(1, 255) if f"{prefix}.{i}" != local_ip]
    await asyncio.gather(*(probe(ip) for ip in targets))
    return found


def discover_robots(
    timeout: float = 2.5,
    fallback_subnet: bool = True,
    port: int = DEFAULT_WS_PORT,
) -> list[DiscoveredRobot]:
    """Discover DU UI ESP32 robots via mDNS, falling back to /24 subnet scan."""
    zc = Zeroconf()
    listener = _DUListener()
    try:
        ServiceBrowser(zc, MDNS_SERVICE_TYPE, listener)
        time.sleep(timeout)
    finally:
        zc.close()

    robots = list(listener.robots.values())
    if not robots and fallback_subnet:
        robots = asyncio.run(_scan_subnet(port))
    return robots


async def async_discover_robots(
    timeout: float = 2.5,
    fallback_subnet: bool = True,
    port: int = DEFAULT_WS_PORT,
) -> list[DiscoveredRobot]:
    """Async wrapper for discovering DU UI ESP32 robots."""
    zc = Zeroconf()
    listener = _DUListener()
    try:
        ServiceBrowser(zc, MDNS_SERVICE_TYPE, listener)
        await asyncio.sleep(timeout)
    finally:
        zc.close()

    robots = list(listener.robots.values())
    if not robots and fallback_subnet:
        robots = await _scan_subnet(port)
    return robots

