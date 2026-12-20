**Audit and harden both `DU_UI` (ESP32 firmware) and `dubant` (Python CLI/TUI) so first-time users avoid common upload/connection issues and see the exact same clean terminal styling on Windows, macOS, and Linux.

Repositories:
- Main monorepo: `/media/bumble/DATA_DISK/X-WEB/DU-UI`
- Arduino/PlatformIO mirror: `/media/bumble/DATA_DISK/X-WEB/DU_UI_arduino_mirror`

Goals:
1. Prevent & diagnose common ESP32 setup/upload/connection failures in `DU_UI` and `dubant doctor`:
   - In `DU_UI` examples (`BasicRover`, `FullShowcase`, `StopTimeTest`):
     - Add a clear warning comment above `WIFI_SSID` stating ESP32 only supports 2.4 GHz Wi-Fi (not 5 GHz).
     - Add a Wi-Fi connect timeout (e.g., 15 seconds) with a clear Serial message explaining possible causes (wrong SSID/password, 5 GHz network, weak signal) instead of looping forever on `Connecting...`.
     - Note which strapping pins (GPIO 0, 2, 12) and UART pins (GPIO 1, 3) should stay clear during flashing.
   - In `dubant doctor`:
     - Check Python version, installed `dubant` version, port availability, mDNS/Zeroconf support, and common OS-level serial blockers (on Linux: `dialout` group membership and `brltty` conflicts; on Windows: missing CH340/CP2102 COM port drivers; on macOS: USB-serial permissions).
     - Print a short, actionable fix next to any failing check.
     - Add a clear tip for `No serial data received` (hold `BOOT`, swap data cable, lower upload speed to `115200`, disconnect wiring on TX/RX/GPIO0).

2. Consistent cross-platform terminal styling when running `dubant` on Windows, macOS, and Linux:
   - Audit all CLI output, banners, colors, tables, box-drawing characters, emojis, and the Textual `--tui` view across `host/dubant/`.
   - Ensure UTF-8 / ANSI color support is initialized cleanly on Windows (`colorama` or `rich` console configuration with `legacy_windows=False` / automatic fallback when ANSI or UTF-8 isn't supported).
   - Provide clean ASCII fallbacks for box-drawing characters and icons if `sys.stdout.encoding` is not UTF-8 (e.g., default Windows CMD `cp1252`), so characters never turn into `???` or garbled symbols.
   - Ensure the default `dubant` command (banner, status output, prompts, errors) and `dubant --tui` look consistent across Windows Terminal, PowerShell, CMD, and Linux/macOS terminals.
   - Keep `pyproject.toml` dependencies clean (e.g., add `colorama` on Windows if needed, or rely purely on `rich`/`textual`).

3. Verification & deliverables:
   - Run all C++ native tests and Python host tests (`host/tests`).
   - Add a quick unit test simulating a non-UTF-8 (`cp1252`) Windows stdout encoding to confirm `dubant` prints cleanly without `UnicodeEncodeError`.
   - Update `HOW_TO_USE.md` and `README.md` with a concise Windows/Linux/macOS troubleshooting section.
   - Summarize all changes made, test results, and any remaining `UNVERIFIED` items (physical Windows CMD/PowerShell test and ESP32 hardware smoke test).**# DU UI (`dubant`)

[![PyPI version](https://img.shields.io/pypi/v/dubant)](https://pypi.org/project/dubant/)
[![PyPI downloads](https://static.pepy.tech/badge/dubant)](https://pepy.tech/projects/dubant)
[![GitHub release](https://img.shields.io/github/v/release/dkworks108/DU_UI?label=DU_UI%20ESP32)](https://github.com/dkworks108/DU_UI/releases)
[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/License-PolyForm%20Noncommercial%201.0.0-blue.svg)](LICENSE)

Zero-configuration, dual-mode (**Localhost Web Dashboard** + **Textual Terminal UI**) controller for **ESP32** robots over Wi-Fi.

Flash `DU_UI` to your ESP32, run `dubant` on your laptop, and drive immediately—no HTML/CSS/JS on the ESP32, no static IPs, and no mobile app required.

**Official Registries & Docs:**
- **Detailed Guide:** [How to Use DU UI (`HOW_TO_USE.md`)](HOW_TO_USE.md)
- **Python Host (`dubant`):** [PyPI](https://pypi.org/project/dubant/) · [Download Stats (PePy)](https://pepy.tech/projects/dubant) · [PyPIStats](https://pypistats.org/packages/dubant)
- **ESP32 Firmware (`DU_UI`):** **Arduino IDE Library Manager** (`DU_UI`) · [PlatformIO Registry](https://registry.platformio.org/libraries/dkworks108/DU_UI) · [GitHub Releases (.zip)](https://github.com/dkworks108/DU_UI/releases)

---

## 1. Install `dubant` (Laptop / Host)

```bash
# Recommended (works on Linux, macOS, and Windows with Python 3.9+)
pipx install dubant
# or with pip / uv:
pip install --upgrade dubant
uv tool install dubant
```

Or download standalone binaries / `.deb` packages from [GitHub Releases](https://github.com/dkworks108/DU-UI/releases).

Verify installation:
```bash
dubant --version
```

---

## 2. Install `DU_UI` (ESP32 Firmware)

### Option A: Arduino IDE Library Manager (Recommended)
1. Open **Sketch → Include Library → Manage Libraries…**
2. Search for **`DU_UI`** and click **Install**.
3. When prompted for dependencies, click **Install all** to automatically install **`WebSockets`** and **`ArduinoJson`**.
4. Open **File → Examples → DU_UI → BasicRover** (or **FullShowcase** for all v1.2 widgets).

### Option B: PlatformIO (`platformio.ini`)
```ini
lib_deps =
  dkworks108/DU_UI@^1.2.0
```
Or via PlatformIO CLI:
```bash
pio pkg install --library "dkworks108/DU_UI"
```

### Option C: Manual `.ZIP` Install
Download `DU_UI-1.2.0.zip` from [DU_UI Releases](https://github.com/dkworks108/DU_UI/releases) and use **Sketch → Include Library → Add .ZIP Library…**.

---

## 3. How to Use (Step-by-Step)

### Step 1 — Flash Your ESP32
```cpp
#include <DU_UI.h>

DU_UI du("basic-rover");

void onDrive(float x, float y) { /* x, y in [-1.0, 1.0] */ }
void onSpeed(float v) { du.setSpeedCap(v / 100.0f); }
void onFailsafe() { /* STOP ALL MOTORS */ }

void setup() {
  Serial.begin(115200);
  du.safeBegin({2, 4, 12, 13}, LOW);     // Drive motor pins LOW at boot
  du.setAuthToken("482913");             // Optional 6+ char session PIN
  du.onFailsafeStop(onFailsafe);         // Required safety stop callback

  du.addJoystick("drive", "Drive", onDrive, 0.08f);
  du.addSlider("speed", "Max Speed", 0, 100, 60, onSpeed, 5.0f).unit("%");
  du.begin("YOUR_WIFI_SSID", "YOUR_WIFI_PASS");
}

void loop() {
  du.loop();
}
```

### Step 2 — Connect & Drive from Your Laptop
Make sure your laptop and ESP32 are on the **same Wi-Fi network**, then run:
```bash
dubant
```
1. `dubant` discovers your ESP32 automatically via mDNS (`_duui._tcp.local.`) and opens the localhost web dashboard (`127.0.0.1`).
2. Enter your PIN if prompted (or pass `--pin 482913`).
3. **Arm & Drive:** Click **Arm** in the UI, then use the virtual joystick, **WASD / Arrow keys**, or a USB/Bluetooth gamepad. Press **`Space`** anytime for **E-STOP**.

---

## 4. Quick Command Cheatsheet

```bash
# Auto-discover ESP32 on Wi-Fi and open localhost Web Dashboard
dubant

# Launch terminal-native Textual UI (ideal for SSH / tmux)
dubant --tui

# Practice without hardware using the built-in virtual robot
dubant sim

# Connect with a session PIN
dubant --pin 482913

# Connect directly by IP/host (bypasses mDNS on strict routers)
dubant --host 192.168.1.45 --pin 482913

# Scan Wi-Fi for active DU UI robots
dubant scan

# Record session telemetry & commands to .jsonl, then export to CSV
dubant --record run.jsonl
dubant export run.jsonl --out run.csv

# Diagnose Python deps, serial/driver hints, mDNS multicast, and local ports
dubant doctor
```

### Quick Troubleshooting (Windows / macOS / Linux)
- **Wi-Fi won't connect:** ESP32 only supports **2.4 GHz Wi-Fi** (not 5 GHz). `DU_UI` times out after 15s and prints diagnostics on Serial.
- **Upload fails (`No serial data received`):** Hold **`BOOT`**, use a data USB cable, lower upload speed to **`115200`**, and keep **GPIO 0, 2, 12** and **GPIO 1/3 (TX/RX)** clear while flashing.
- **USB-Serial drivers / permissions:**
  - **Linux:** `sudo usermod -aG dialout $USER` (re-login) and `sudo apt remove brltty` if CH340/CP2102 ports disconnect.
  - **Windows:** Install **CH340** or **CP2102** drivers if no COM port shows in Device Manager.
  - **macOS:** Check `/dev/cu.*usb*` and allow Local Network access when prompted.
  - See [HOW_TO_USE.md](HOW_TO_USE.md#5-troubleshooting-windows--macos--linux) for details.

---

## Non-Commercial Use Only

`DU UI` (`dubant`) is licensed under the **PolyForm Noncommercial License 1.0.0** (see [LICENSE](LICENSE)).

It is **free for personal, student, academic, and noncommercial research use**. **Commercial use is strictly prohibited** without separate written permission from the licensor.
