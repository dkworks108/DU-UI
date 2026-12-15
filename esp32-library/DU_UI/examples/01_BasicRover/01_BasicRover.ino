#include <WiFi.h>
#include <DU_UI.h>

const char* WIFI_SSID = "YOUR_WIFI_SSID";
const char* WIFI_PASS = "YOUR_WIFI_PASSWORD";

DU_UI ui("basic-rover");

float speedScale = 0.8f;
bool headlightsOn = false;

void stopMotors() {
  // Replace with your motor driver PWM stop logic
  ui.log("Failsafe: motors stopped");
}

void setup() {
  Serial.begin(115200);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) {
    delay(300);
  }

  ui.setAuthToken("4829");
  ui.setFailsafeTimeout(400);
  ui.onFailsafeStop(stopMotors);

  ui.addJoystick("drive", "Drive Stick", [](float x, float y) {
    float left = constrain(y + x, -1.0f, 1.0f) * speedScale;
    float right = constrain(y - x, -1.0f, 1.0f) * speedScale;
    (void)left;
    (void)right;
  });

  ui.addSlider("speed", "Max Speed", 0.2f, 1.0f, 0.8f, [](float val) {
    speedScale = val;
  });

  ui.addToggle("lights", "Headlights", false, [](bool state) {
    headlightsOn = state;
    ui.log(state ? "Headlights ON" : "Headlights OFF");
  });

  ui.addButton("horn", "Horn", []() {
    ui.log("Beep!");
  });

  ui.begin();
}

void loop() {
  ui.loop();

  static unsigned long lastTelem = 0;
  if (millis() - lastTelem > 1000) {
    lastTelem = millis();
    ui.sendTelemetry("bat", "Battery", 11.8f, "V");
    ui.sendTelemetry("rssi", "Wi-Fi RSSI", (float)WiFi.RSSI(), "dBm");
  }
}

