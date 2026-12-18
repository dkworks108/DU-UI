"""Central theme, gradient ASCII banner, and spinner helper for DU UI (`dubant`)."""

from __future__ import annotations

import os
import sys
from contextlib import nullcontext
from typing import Any, ContextManager

# Cyberpunk / Robotics palette
GRADIENT_COLORS = ["#00f5ff", "#7b2cbf", "#ff006e"]
ALERT_COLORS = ["#ff006e", "#ffbe0b", "#ef4444"]
BANNER_TEXT = "DUBANT"
PLAIN_BANNER = "=== DU UI (dubant) ==="


def _supports_rich_color() -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if not sys.stdout.isatty():
        return False
    return True


def print_banner(console: Any = None, subtitle: str = "Zero-Config ESP32 Robot Controller") -> None:
    """Print the `ansi_shadow` gradient banner, falling back cleanly on plain/CI terminals."""
    if not _supports_rich_color() or console is None:
        print(f"{PLAIN_BANNER} — {subtitle}")
        return

    try:
        from rich_pyfiglet import RichFiglet  # type: ignore

        fig = RichFiglet(
            BANNER_TEXT,
            font="ansi_shadow",
            colors=GRADIENT_COLORS,
            horizontal=True,
        )
        console.print(fig)
        console.print(f"[bold cyan]{subtitle}[/bold cyan]\n")
    except Exception:
        console.print(f"[bold cyan]{PLAIN_BANNER}[/bold cyan] — {subtitle}\n")


def scan_spinner(console: Any, message: str) -> ContextManager[Any]:
    """Return a Rich status spinner (`aesthetic` with `dots` fallback) or nullcontext."""
    if console is None or not _supports_rich_color():
        print(message)
        return nullcontext()

    for spinner_name in ("aesthetic", "dots"):
        try:
            return console.status(f"[bold cyan]{message}[/bold cyan]", spinner=spinner_name)
        except Exception:
            continue
    return nullcontext()

