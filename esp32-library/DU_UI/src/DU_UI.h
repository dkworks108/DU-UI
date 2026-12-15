// DU_UI.h
#pragma once

#if !defined(ESP32)
  #error "DU UI supports ESP32 boards only."
#endif

#include <Arduino.h>
#include <WiFi.h>
#include <ESPmDNS.h>
#include <WebSocketsServer.h>
#include <ArduinoJson.h>
#include <functional>

#define DU_MAX_CONTROLS 16

struct DUControl {
  String id;
  String kind;   // "joystick", "slider", "button", "toggle"
  String label;
  float minVal;
  float maxVal;
  float defaultVal;
  float deadzone;
  bool boolState;
  std::function<void(float, float)> joyCb;
  std::function<void(float)> sliderCb;
  std::function<void()> btnCb;
  std::function<void(bool)> toggleCb;
};

class DU_UI {
private:
  String _name;
  uint16_t _port;
  String _authToken = "";
  bool _clientAuthed[WEBSOCKETS_SERVER_CLIENT_MAX] = {false};
  uint8_t _failedAttempts = 0;
  unsigned long _lockoutUntil = 0;

  WebSocketsServer _ws;
  DUControl _controls[DU_MAX_CONTROLS];
  int _count = 0;
  unsigned long _lastHeartbeat = 0;
  unsigned long _failsafeTimeout = 400;
  bool _clientActive = false;
  std::function<void()> _failsafeCb = nullptr;

  void sendManifest(uint8_t clientNum) {
    JsonDocument doc;
    doc["type"] = "manifest";
    doc["proto"] = "1.0";
    doc["robot_name"] = _name;
    doc["auth_required"] = (_authToken.length() > 0);

    JsonArray arr = doc["controls"].to<JsonArray>();
    for (int i = 0; i < _count; i++) {
      JsonObject obj = arr.add<JsonObject>();
      obj["id"] = _controls[i].id;
      obj["kind"] = _controls[i].kind;
      obj["label"] = _controls[i].label;
      if (_controls[i].kind == "slider") {
        obj["min"] = _controls[i].minVal;
        obj["max"] = _controls[i].maxVal;
        obj["val"] = _controls[i].defaultVal;
      } else if (_controls[i].kind == "toggle") {
        obj["val"] = _controls[i].boolState;
      }
    }
    String out;
    serializeJson(doc, out);
    _ws.sendTXT(clientNum, out);
  }

  void handleIncoming(uint8_t num, uint8_t* payload) {
    if (millis() < _lockoutUntil) return;

    JsonDocument doc;
    if (deserializeJson(doc, payload)) return;

    const char* type = doc["type"];
    if (!type) return;

    // 1. Handle Authentication Handshake
    if (strcmp(type, "auth") == 0) {
      const char* token = doc["token"] | "";
      if (_authToken.length() == 0 || _authToken.equals(token)) {
        _clientAuthed[num] = true;
        _failedAttempts = 0;
        _ws.sendTXT(num, "{\"type\":\"auth_ok\"}");
        sendManifest(num);
      } else {
        _failedAttempts++;
        _ws.sendTXT(num, "{\"type\":\"auth_fail\"}");
        if (_failedAttempts >= 5) {
          _lockoutUntil = millis() + 30000; // 30s lockout
          _failedAttempts = 0;
        }
      }
      return;
    }

    // Block all commands if unauthenticated
    if (_authToken.length() > 0 && !_clientAuthed[num]) {
      _ws.sendTXT(num, "{\"type\":\"auth_required\"}");
      return;
    }

    _lastHeartbeat = millis();
    _clientActive = true;

    if (strcmp(type, "cmd") != 0) return;
    const char* id = doc["id"];
    if (!id) return;

    for (int i = 0; i < _count; i++) {
      if (_controls[i].id == id) {
        if (_controls[i].kind == "joystick" && _controls[i].joyCb) {
          float x = doc["x"] | 0.0f;
          float y = doc["y"] | 0.0f;
          if (fabs(x) < _controls[i].deadzone) x = 0.0f;
          if (fabs(y) < _controls[i].deadzone) y = 0.0f;
          _controls[i].joyCb(x, y);
        } else if (_controls[i].kind == "slider" && _controls[i].sliderCb) {
          _controls[i].sliderCb(doc["val"] | _controls[i].defaultVal);
        } else if (_controls[i].kind == "button" && _controls[i].btnCb) {
          _controls[i].btnCb();
        } else if (_controls[i].kind == "toggle" && _controls[i].toggleCb) {
          _controls[i].boolState = doc["val"] | false;
          _controls[i].toggleCb(_controls[i].boolState);
        }
        break;
      }
    }
  }

public:
  DU_UI(String robotName, uint16_t wsPort = 81)
    : _name(robotName), _port(wsPort), _ws(wsPort) {}

  void setAuthToken(String token) { _authToken = token; }
  void setFailsafeTimeout(unsigned long ms) { _failsafeTimeout = ms; }
  void onFailsafeStop(std::function<void()> cb) { _failsafeCb = cb; }

  void addJoystick(String id, String label, std::function<void(float, float)> cb, float deadzone = 0.05f) {
    if (_count >= DU_MAX_CONTROLS) return;
    _controls[_count++] = {id, "joystick", label, 0, 0, 0, deadzone, false, cb, nullptr, nullptr, nullptr};
  }

  void addSlider(String id, String label, float minV, float maxV, float defV, std::function<void(float)> cb) {
    if (_count >= DU_MAX_CONTROLS) return;
    _controls[_count++] = {id, "slider", label, minV, maxV, defV, 0, false, nullptr, cb, nullptr, nullptr};
  }

  void addButton(String id, String label, std::function<void()> cb) {
    if (_count >= DU_MAX_CONTROLS) return;
    _controls[_count++] = {id, "button", label, 0, 0, 0, 0, false, nullptr, nullptr, cb, nullptr};
  }

  void addToggle(String id, String label, bool defState, std::function<void(bool)> cb) {
    if (_count >= DU_MAX_CONTROLS) return;
    _controls[_count++] = {id, "toggle", label, 0, 0, 0, 0, defState, nullptr, nullptr, nullptr, cb};
  }

  void begin() {
    WiFi.setSleep(false);
    if (MDNS.begin(_name.c_str())) {
      MDNS.addService("duui", "tcp", _port);
    }
    _ws.begin();
    _ws.onEvent([this](uint8_t num, WStype_t type, uint8_t* payload, size_t length) {
      if (type == WStype_CONNECTED) {
        _clientAuthed[num] = (_authToken.length() == 0);
        if (_clientAuthed[num]) {
          _lastHeartbeat = millis();
          _clientActive = true;
          sendManifest(num);
        } else {
          _ws.sendTXT(num, "{\"type\":\"auth_required\"}");
        }
      } else if (type == WStype_TEXT) {
        handleIncoming(num, payload);
      } else if (type == WStype_DISCONNECTED) {
        _clientAuthed[num] = false;
        _clientActive = false;
        if (_failsafeCb) _failsafeCb();
      }
    });
  }

  void loop() {
    _ws.loop();
    if (_clientActive && (millis() - _lastHeartbeat > _failsafeTimeout)) {
      _clientActive = false;
      if (_failsafeCb) _failsafeCb();
    }
  }

  void sendTelemetry(String id, String label, float value, String unit = "") {
    JsonDocument doc;
    doc["type"] = "telemetry";
    doc["id"] = id;
    doc["label"] = label;
    doc["val"] = value;
    doc["unit"] = unit;
    String out;
    serializeJson(doc, out);
    _ws.broadcastTXT(out);
  }

  void log(String msg) {
    JsonDocument doc;
    doc["type"] = "log";
    doc["msg"] = msg;
    String out;
    serializeJson(doc, out);
    _ws.broadcastTXT(out);
  }
};

