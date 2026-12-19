# DU UI (`dubant`)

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

# Diagnose Python deps, mDNS multicast, and local ports
dubant doctor
```

---

## Non-Commercial Use Only

`DU UI` (`dubant`) is licensed under the **PolyForm Noncommercial License 1.0.0** (see [LICENSE](LICENSE)).

It is **free for personal, student, academic, and noncommercial research use**. **Commercial use is strictly prohibited** without separate written permission from the licensor.
