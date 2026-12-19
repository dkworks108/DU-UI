# DU UI (`dubant`)

Zero-configuration, dual-mode (**Localhost Web Dashboard** + **Textual Terminal UI**) controller for **ESP32** robots over Wi-Fi.

Flash `DU_UI` to your ESP32, run `dubant` on your laptop, and drive immediately—no HTML/CSS/JS on the ESP32, no static IPs, and no mobile app required.

**Supported Registries:**
- **Python Host (`dubant`):** [PyPI (`pip install dubant`)](https://pypi.org/project/dubant/)
- **ESP32 Firmware (`DU_UI`):** **Arduino IDE Library Manager** & **PlatformIO Registry** (`dkworks108/DU_UI`)

---

## 1. Install `dubant` (Choose Your OS)

### Linux (Ubuntu / Debian / Raspberry Pi OS)
```bash
# Option A: .deb package (no Python setup required)
sudo apt install ./dubant_1.0.0_amd64.deb

# Option B: Snap Store
sudo snap install dubant

# Option C: pipx (isolated Python CLI)
pipx install du-ui

# Option D: Docker (GitHub Packages / GHCR)
docker run --rm -it --net=host ghcr.io/dkworks108/dubant:latest --tui
```

### macOS
```bash
# Option A: Homebrew
brew install dubant

# Option B: pipx
pipx install du-ui
```

### Windows (PowerShell / CMD)
```powershell
# Option A: pipx or uv (recommended)
pipx install du-ui
# or: uv tool install du-ui

# Option B: Standalone .exe
# Download dubant-windows-amd64.exe from GitHub Releases and run it from PowerShell/CMD.
```

Verify installation:
```bash
dubant --version
```

---

## 2. ESP32 Setup (Arduino IDE & PlatformIO)

### Install via Arduino IDE Library Manager (Recommended)
1. Open **Sketch → Include Library → Manage Libraries…**
2. Search for **`DU_UI`** and click **Install**.
3. When prompted for dependencies, click **Install all** to automatically install **`WebSockets`** and **`ArduinoJson`**.
4. Open **File → Examples → DU_UI → 01_BasicRover** (or **BasicRover**).

<details>
<summary>Manual / .ZIP installation (alternative)</summary>

1. Copy `esp32-library/DU_UI` into your Arduino `libraries/` folder (or **Sketch → Include Library → Add .ZIP Library...**).
2. Install dependencies via Library Manager: **ArduinoJson** (v7+) and **WebSockets** (by Markus Sattler).

</details>

### PlatformIO (`platformio.ini` / PlatformIO Registry)
```ini
lib_deps =
  dkworks108/DU_UI@^1.2.0
  ; Or directly from GitHub:
  ; https://github.com/dkworks108/DU_UI.git#v1.2.0
```
Or via PlatformIO CLI:
```bash
pio pkg install --library "dkworks108/DU_UI"
```

### Quick-Start ESP32 Sketch
```cpp
#include <WiFi.h>
#include <DU_UI.h>

DU_UI ui("basic-rover");

void setup() {
  Serial.begin(115200);
  WiFi.begin("YOUR_WIFI_SSID", "YOUR_WIFI_PASS");
  while (WiFi.status() != WL_CONNECTED) delay(300);

  ui.setAuthToken("4829");
  ui.onFailsafeStop([]() { /* stop all motors */ });
  ui.addJoystick("drive", "Drive", [](float x, float y) { /* x, y in [-1, 1] */ });
  ui.begin();
}

void loop() {
  ui.loop();
}
```

---

## 3. Quick Usage Cheatsheet

```bash
# Auto-discover ESP32 on Wi-Fi and open localhost:8000 Web Dashboard
dubant

# Launch terminal-native Textual UI (ideal for SSH / tmux)
dubant --tui

# Connect to a PIN-protected robot
dubant --pin 4829

# Connect directly by IP (bypasses mDNS on strict routers)
dubant --ip 192.168.1.45 --pin 4829

# Scan Wi-Fi for active DU UI robots
dubant scan

# Record all commands & telemetry to CSV
dubant --record run.csv

# Diagnose Python deps, mDNS multicast, and local ports
dubant doctor
```

---

## Non-Commercial Use Only

`DU UI` (`dubant`) is licensed under the **PolyForm Noncommercial License 1.0.0** (see [LICENSE](LICENSE)).

It is **free for personal, student, academic, and noncommercial research use**. **Commercial use is strictly prohibited** without separate written permission from the licensor.
