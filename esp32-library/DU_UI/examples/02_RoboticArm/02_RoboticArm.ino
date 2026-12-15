#include <WiFi.h>
#include <DU_UI.h>

const char* WIFI_SSID = "YOUR_WIFI_SSID";
const char* WIFI_PASS = "YOUR_WIFI_PASSWORD";

DU_UI ui("robotic-arm");

void setup() {
  Serial.begin(115200);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) {
    delay(300);
  }

  ui.addSlider("base", "Base Yaw", 0, 180, 90, [](float angle) {
    (void)angle; // Write to servo
  });
  ui.addSlider("shoulder", "Shoulder Pitch", 15, 165, 90, [](float angle) {
    (void)angle;
  });
  ui.addSlider("elbow", "Elbow Pitch", 15, 165, 90, [](float angle) {
    (void)angle;
  });
  ui.addToggle("gripper", "Gripper", false, [](bool closed) {
    ui.log(closed ? "Gripper CLOSED" : "Gripper OPEN");
  });
  ui.addButton("home", "Home All", []() {
    ui.log("Homing robotic arm...");
  });

  ui.begin();
}

void loop() {
  ui.loop();
}

