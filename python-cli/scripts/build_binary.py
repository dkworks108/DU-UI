"""Build a standalone single-file `dubant` binary using PyInstaller."""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from pathlib import Path


def main() -> int:
    cli_dir = Path(__file__).resolve().parents[1]
    entry = cli_dir / "du_ui" / "cli.py"
    static_dir = cli_dir / "du_ui" / "static"
    dist_dir = cli_dir / "dist"
    build_dir = cli_dir / "build"

    sep = ";" if platform.system() == "Windows" else ":"
    add_data = f"{static_dir}{sep}du_ui/static"

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",
        "--name",
        "dubant",
        "--distpath",
        str(dist_dir),
        "--workpath",
        str(build_dir),
        "--specpath",
        str(build_dir),
        "--add-data",
        add_data,
        "--hidden-import",
        "uvicorn.logging",
        "--hidden-import",
        "uvicorn.loops.auto",
        "--hidden-import",
        "uvicorn.protocols.http.auto",
        "--hidden-import",
        "uvicorn.protocols.websockets.auto",
        "--hidden-import",
        "uvicorn.lifespan.on",
        "--hidden-import",
        "zeroconf._utils.ipaddress",
        "--collect-submodules",
        "textual",
        str(entry),
    ]

    env = os.environ.copy()
    env["PYTHONPATH"] = str(cli_dir)
    subprocess.check_call(cmd, cwd=str(cli_dir), env=env)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

