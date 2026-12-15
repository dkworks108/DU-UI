#include <WiFi.h>
#include <DU_UI.h>

const char* WIFI_SSID = "YOUR_WIFI_SSID";
const char* WIFI_PASS = "YOUR_WIFI_PASSWORD";

DU_UI ui("pid-tuner");

float kp = 1.20f;
float ki = 0.05f;
float kd = 0.15f;

void setup() {
  Serial.begin(115200);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) {
    delay(300);
  }

  ui.addSlider("kp", "Kp", 0.0f, 10.0f, kp, [](float v) { kp = v; });
  ui.addSlider("ki", "Ki", 0.0f, 2.0f, ki, [](float v) { ki = v; });
  ui.addSlider("kd", "Kd", 0.0f, 2.0f, kd, [](float v) { kd = v; });
  ui.addButton("reset_i", "Reset Integral", []() {
    ui.log("Integral accumulator reset.");
  });

  ui.begin();
}

void loop() {
  ui.loop();

  static unsigned long lastTelem = 0;
  if (millis() - lastTelem > 500) {
    lastTelem = millis();
    ui.sendTelemetry("kp_live", "Kp", kp, "");
    ui.sendTelemetry("ki_live", "Ki", ki, "");
    ui.sendTelemetry("kd_live", "Kd", kd, "");
  }
}

