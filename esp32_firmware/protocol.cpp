#include "protocol.h"

static String rxBuffer = "";

void protocolInit(unsigned long baudrate) {
  Serial.begin(baudrate);
  rxBuffer.reserve(256);
}

// Lightweight JSON field extractor for ESP32
static String extractJsonField(const String& json, const String& key) {
  String searchKey = "\"" + key + "\":";
  int startIdx = json.indexOf(searchKey);
  if (startIdx < 0) return "";
  startIdx += searchKey.length();

  while (startIdx < json.length() && (json[startIdx] == ' ' || json[startIdx] == '\t')) {
    startIdx++;
  }

  if (startIdx >= json.length()) return "";

  if (json[startIdx] == '\"') {
    startIdx++;
    int endIdx = json.indexOf('\"', startIdx);
    if (endIdx < 0) return "";
    return json.substring(startIdx, endIdx);
  } else {
    int endIdx = startIdx;
    while (endIdx < json.length() && json[endIdx] != ',' && json[endIdx] != '}' && json[endIdx] != ' ' && json[endIdx] != '\r' && json[endIdx] != '\n') {
      endIdx++;
    }
    return json.substring(startIdx, endIdx);
  }
}

bool readInboundMessage(InboundMessage& msg) {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      if (rxBuffer.length() == 0) continue;

      String line = rxBuffer;
      rxBuffer = "";

      msg.valid = false;
      msg.buzzer = true;
      msg.type = extractJsonField(line, "type");
      if (msg.type.length() == 0) return false;

      if (msg.type == "alert") {
        msg.event_id = extractJsonField(line, "event_id");
        msg.device = extractJsonField(line, "device");
        msg.seat = extractJsonField(line, "seat");
        String confStr = extractJsonField(line, "confidence");
        msg.confidence = confStr.toFloat();
        String buzzStr = extractJsonField(line, "buzzer");
        if (buzzStr == "false" || buzzStr == "0") msg.buzzer = false;
        msg.valid = true;
      } else if (msg.type == "buzzer") {
        String enStr = extractJsonField(line, "enabled");
        msg.buzzer = !(enStr == "false" || enStr == "0");
        msg.valid = true;
      } else if (msg.type == "system") {
        msg.state = extractJsonField(line, "state");
        msg.valid = true;
      } else if (msg.type == "reset" || msg.type == "heartbeat") {
        msg.valid = true;
      }

      return msg.valid;
    } else {
      if (rxBuffer.length() < 512) {
        rxBuffer += c;
      }
    }
  }
  return false;
}

void sendStatus(SystemState state, bool irActive) {
  Serial.print("{\"type\":\"status\",\"state\":\"");
  Serial.print(stateToString(state));
  Serial.print("\",\"ir_active\":");
  Serial.print(irActive ? "true" : "false");
  Serial.println("}");
}

void sendIREvent(bool irActive, int rawVal) {
  Serial.print("{\"type\":\"ir_status\",\"ir_active\":");
  Serial.print(irActive ? "true" : "false");
  Serial.print(",\"raw_val\":");
  Serial.print(rawVal);
  Serial.println("}");
}

void sendButtonEvent(const char* buttonName) {
  Serial.print("{\"type\":\"button\",\"button\":\"");
  Serial.print(buttonName);
  Serial.println("\"}");
}

void sendHeartbeat() {
  Serial.println("{\"type\":\"heartbeat\"}");
}

void sendError(const char* errorCode) {
  Serial.print("{\"type\":\"error\",\"code\":\"");
  Serial.print(errorCode);
  Serial.println("\"}");
}
