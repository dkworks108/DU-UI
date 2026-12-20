# How to Use DU UI (`dubant` + `DU_UI`)

A complete, step-by-step guide to installing, wiring into your ESP32 sketch, and driving your robot with **DU UI (`dubant`)**.

> **Note:** Native C++ core tests, 3-board `arduino-cli` builds (`esp32`, `esp32s3`, `esp32c3`), and 37 Python host/simulator tests pass. Physical hardware bench tests (`StopTimeTest.ino` and live Wi-Fi/mDNS) are **UNVERIFIED** until you test them on your own board—always lift robot wheels off the ground during initial testing and keep a physical power switch within reach.

---

## 1. How It Works

```text
ESP32 (DU_UI library)  <-- Wi-Fi / WebSocket (port 81) -->  Laptop (dubant CLI)  -->  Browser (127.0.0.1) or Terminal (--tui)
```

- Your **ESP32 sketch** declares controls (`addJoystick`, `addSlider`, `addButton`, etc.) and sends telemetry. No HTML, CSS, or JavaScript is stored on the ESP32.
- Your **laptop** runs `dubant`, discovers the ESP32 via mDNS (`_duui._tcp.local.`), authenticates with HMAC-SHA256 challenge-response (if a PIN is set), and renders the matching UI locally.

---

## 2. Installation

### A. Laptop Host (`dubant`)
Requires Python 3.9+:
```bash
pipx install dubant
# or:
pip install --upgrade dubant
```
Check your setup anytime with:
```bash
dubant --version
dubant doctor
```

### B. ESP32 Library (`DU_UI`)
- **Arduino IDE:** **Sketch → Include Library → Manage Libraries…** → search **`DU_UI`** → **Install** → **Install all** (automatically installs `WebSockets` and `ArduinoJson`).
- **PlatformIO (`platformio.ini`):**
  ```ini
  lib_deps =
    dkworks108/DU_UI@^1.2.0
  ```
- **Manual `.ZIP`:** Download `DU_UI-1.2.0.zip` from [GitHub Releases](https://github.com/dkworks108/DU_UI/releases) → **Sketch → Include Library → Add .ZIP Library…**.

---

## 3. Writing Your ESP32 Sketch (`DU_UI` v1.2)

### Minimal Rover Sketch
```cpp
#include <DU_UI.h>

DU_UI du("my-rover"); // Optional name & WebSocket port (default 81)

void onDrive(float x, float y) {
  // x, y are in [-1.0, 1.0] (already deadzoned & scaled by speed cap)
}

void onSpeed(float v) {
  du.setSpeedCap(v / 100.0f); // 0.0 .. 1.0
}

void onFailsafe() {
  // REQUIRED: drive all motor pins to a safe stopped state
}

void setup() {
  Serial.begin(115200);
  du.safeBegin({2, 4, 12, 13}, LOW); // Force motor pins LOW before Wi-Fi starts
  du.setAuthToken("482913");         // Recommended: 6+ character PIN
  du.setFailsafeTimeout(400);        // Stop motors after 400 ms silence
  du.onFailsafeStop(onFailsafe);

  du.addJoystick("drive", "Drive", onDrive, 0.08f);
  du.addSlider("speed", "Max Speed", 0, 100, 60, onSpeed, 5.0f).unit("%");

  du.begin("YOUR_WIFI_SSID", "YOUR_WIFI_PASS");
}

void loop() {
  du.loop();
}
```

### All Registration Rules
- Register all tabs, groups, and controls **before** `du.begin(...)`.
- Control `id`s must match `[a-z0-9_]{1,24}` and be unique.
- Callbacks are plain function pointers (or `(cb, void* ctx)` overloads).
- Every `add*()` returns a `DuControl` handle supporting fluent chaining:
  `.unit()`, `.group()`, `.tab()`, `.hint()`, `.confirm()`, `.arm()`, `.disabled()`, `.hidden()`, `.order()`, `.key()`, `.size(w, h)`, `.persist()`, `.invert()`, `.ramp(ms)`.

### Available Widgets & Helpers

| Category | Methods |
|---|---|
| **Layout** | `addTab(id, label, order)`, `addGroup(id, label, tab, order)` |
| **Motion** | `addJoystick(id, label, cb, deadzone)`, `addDriveBase(id, label, leftCb, rightCb, deadzone)`, `setMotorTrim(l, r)`, `driveStop()`, `addDPad(id, label, cb)` |
| **Controls** | `addArmSwitch(id, label, cb)`, `addSlider(...)`, `addNumber(...)`, `addButton(...)`, `addToggle(...)`, `addDropdown(...)`, `addColorPicker(...)`, `addTextInput(...)` |
| **Displays** | `addGauge(...)`, `addLED(...)`, `addLabel(...)`, `addGraph(...)`, `addBattery(...)`, `addStatus(...)` |
| **Runtime Updates** | `setValue(id, val)`, `setEnabled(id, en)`, `setVisible(id, vis)`, `setText(id, txt)`, `setStatus(id, txt, level)` |
| **Telemetry & Logs** | `sendTelemetry(id, val, unit, label)`, `logInfo(msg)`, `logWarn(msg)`, `logError(msg)`, `notify(title, body, level)` |
| **Safety & Diag** | `onEstop(cb)`, `estop()`, `clearEstop()`, `onConnect(cb)`, `onDisconnect(cb)`, `onIdentify(cb)`, `identify()`, `getRtt()`, `getFreeHeap()`, `getResetReason()`, `stats()` |

See [FullShowcase.ino](examples/FullShowcase/FullShowcase.ino) (or `firmware/examples/FullShowcase/FullShowcase.ino`) for a complete compilable example.

---

## 4. Connecting & Driving with `dubant`

### Practice Without Hardware First
```bash
dubant sim
```
Launches a built-in virtual ESP32 robot and opens the controller so you can test the UI, arming, E-STOP, and recording without hardware.

### Connect to a Real ESP32
1. Ensure your laptop and ESP32 are on the **same Wi-Fi network** (or connect to the ESP32's SoftAP if using `du.beginSoftAP("MyBot", "12345678")`).
2. Run:
   ```bash
   # Web Dashboard (opens http://127.0.0.1:...)
   dubant

   # Or Terminal UI (great for SSH / headless Linux / tmux)
   dubant --tui
   ```
3. Enter your PIN if prompted (or pass `--pin 482913`).
4. **Arming:** Click **Arm** in the UI before driving. Release all controls to neutral (`0, 0`) before arming.
5. **Drive Controls:**
   - **Browser:** Virtual analog joystick, **WASD / Arrow keys**, or any HTML5 **Gamepad**.
   - **Terminal (`--tui`):** Hold **WASD / Arrow keys** to steer (releasing returns to neutral).
   - **Emergency Stop:** Press **`Space`** anytime to latch E-STOP. Press **Clear E-STOP** (or `c` in TUI) after resolving the issue.

### Useful CLI Commands
```bash
dubant scan                              # List active DU_UI robots on Wi-Fi
dubant --host 192.168.1.45 --pin 482913  # Connect directly by IP (skips mDNS)
dubant --name my-rover                   # Pick a specific robot by name
dubant --record run.jsonl                # Record session (PINs are redacted)
dubant export run.jsonl --out run.csv    # Export recording to CSV
dubant replay run.jsonl                  # Replay a recorded session
dubant doctor                            # Diagnose Python, mDNS, and ports
```

---

## 5. Troubleshooting (Windows / macOS / Linux)

- **ESP32 won't upload (`No serial data received` / `Failed to connect`):**
  - Hold the **`BOOT`** button during upload until `Connecting...` finishes.
  - Swap to a **data-capable USB cable** (many charging cables have no data wires).
  - Lower upload speed to **`115200`** in Arduino IDE / `platformio.ini`.
  - Keep strapping pins (**GPIO 0, 2, 12**) and UART0 (**GPIO 1 TX, GPIO 3 RX**) disconnected while flashing.
- **OS-specific USB-Serial issues:**
  - **Linux:** Add your user to `dialout` (`sudo usermod -aG dialout $USER`, then log out/in) and remove `brltty` if it hijacks CH340/CP2102 ports (`sudo apt remove brltty`).
  - **Windows:** Install **CH340** or **CP2102** USB-to-UART drivers and verify the COM port appears in **Device Manager → Ports (COM & LPT)**.
  - **macOS:** Check `/dev/cu.*usb*` and install CH340/CP210x drivers if the board is not listed.
- **ESP32 Wi-Fi connection times out after 15s:**
  - ESP32 only supports **2.4 GHz Wi-Fi** (not 5 GHz). Verify SSID/password and 2.4 GHz band.
- **Robot not found by `dubant`:**
  - Confirm laptop and ESP32 are on the same subnet (avoid guest/isolated Wi-Fi).
  - Run `dubant doctor` and `dubant scan`.
  - Use `dubant --host <ESP32_IP>` if multicast mDNS is blocked by your router.
- **PIN rejected / Locked out:**
  - After 5 failed attempts, the ESP32 enforces an exponential lockout (30s, 60s, ...). Wait for the countdown and re-enter the PIN configured in `du.setAuthToken(...)`.
- **Motors stop unexpectedly (`Failsafe`):**
  - Check Wi-Fi signal strength and ensure `du.loop()` runs frequently (avoid `delay()` > 50 ms in `loop()`).

---

Licensed under **PolyForm Noncommercial License 1.0.0** (non-commercial personal, educational, and research use only).

