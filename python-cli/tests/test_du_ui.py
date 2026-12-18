"""Unit tests for DU UI (dubant) CLI, discovery, and FastAPI bridge."""

from __future__ import annotations

import csv
import json
import socket
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from du_ui import cli, discovery


class TestCLI(unittest.TestCase):
    def test_help_returns_zero(self) -> None:
        self.assertEqual(cli.main(["help"]), 0)

    def test_banner_plain_fallback_works(self) -> None:
        from du_ui import banner

        banner.print_banner(console=None)
        with banner.scan_spinner(None, "Scanning..."):
            pass

    def test_pin_validation_rejects_short(self) -> None:
        with self.assertRaises(SystemExit) as ctx:
            cli._validate_pin("123")
        self.assertEqual(ctx.exception.code, 2)

    def test_pin_validation_rejects_long(self) -> None:
        with self.assertRaises(SystemExit) as ctx:
            cli._validate_pin("123456789")
        self.assertEqual(ctx.exception.code, 2)

    def test_pin_validation_accepts_4_to_8(self) -> None:
        self.assertEqual(cli._validate_pin("4829"), "4829")
        self.assertEqual(cli._validate_pin(" 12345678 "), "12345678")

    def test_invalid_ip_returns_2(self) -> None:
        self.assertEqual(cli.main(["--ip", "not-an-ip"]), 2)


class TestDiscovery(unittest.TestCase):
    def test_listener_parses_txt_records(self) -> None:
        info = SimpleNamespace(
            addresses=[socket.inet_aton("192.168.1.45")],
            port=81,
            properties={b"auth": b"true", b"rssi": b"-54"},
        )
        fake_zc = SimpleNamespace(get_service_info=lambda _t, _n: info)
        listener = discovery._DUListener()
        listener.add_service(fake_zc, "_duui._tcp.local.", "rover-1._duui._tcp.local.")

        self.assertIn("rover-1", listener.robots)
        bot = listener.robots["rover-1"]
        self.assertEqual(bot.ip, "192.168.1.45")
        self.assertEqual(bot.port, 81)
        self.assertTrue(bot.auth_required)
        self.assertEqual(bot.rssi, -54)
        self.assertEqual(bot.ws_url, "ws://192.168.1.45:81")


class TestBridge(unittest.TestCase):
    def test_create_app_routes_and_csv_header(self) -> None:
        from fastapi.testclient import TestClient
        from du_ui.bridge import create_app

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "run1.csv"
            app = create_app(ws_url="ws://127.0.0.1:65530", pin="4829", record_path=str(csv_path))
            with TestClient(app) as client:
                resp = client.get("/")
                self.assertEqual(resp.status_code, 200)
                self.assertIn("DU UI", resp.text)

                health = client.get("/health")
                self.assertEqual(health.status_code, 200)
                self.assertEqual(health.json()["auth_state"], "pending")

            # Verify CSV header was initialized
            with open(csv_path, newline="", encoding="utf-8") as f:
                rows = list(csv.reader(f))
            self.assertEqual(rows[0], ["timestamp", "direction", "type", "id", "payload"])


if __name__ == "__main__":
    unittest.main()

