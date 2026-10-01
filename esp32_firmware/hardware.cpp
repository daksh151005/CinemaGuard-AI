#include "hardware.h"

static unsigned long lastBuzzerToggle = 0;
static bool buzzerState = false;
static bool buzzerAllowed = false;
static unsigned long buzzerStartTime = 0;
static const unsigned long BUZZER_AUTO_CUTOFF_MS = 15000; // 15 sec safety cutoff

const char* stateToString(SystemState state) {
  switch (state) {
    case STATE_BOOT: return "BOOT";
    case STATE_INITIALIZING: return "INITIALIZING";
    case STATE_READY: return "READY";
    case STATE_MONITORING: return "MONITORING";
    case STATE_DETECTION_CANDIDATE: return "DETECTION_CANDIDATE";
    case STATE_ALERT: return "ALERT";
    case STATE_RESETTING: return "RESETTING";
    case STATE_ERROR: return "ERROR";
    case STATE_COMMUNICATION_LOST: return "COMMUNICATION_LOST";
    default: return "UNKNOWN";
  }
}

SystemState stringToState(const String& str) {
  if (str == "READY") return STATE_READY;
  if (str == "MONITORING") return STATE_MONITORING;
  if (str == "DETECTION_CANDIDATE") return STATE_DETECTION_CANDIDATE;
  if (str == "ALERT") return STATE_ALERT;
  if (str == "RESETTING") return STATE_RESETTING;
  if (str == "ERROR") return STATE_ERROR;
  if (str == "COMMUNICATION_LOST") return STATE_COMMUNICATION_LOST;
  return STATE_READY;
}

void hardwareInit() {
  pinMode(PIN_GREEN_LED, OUTPUT);
  pinMode(PIN_RED_LED, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_IR_TX, OUTPUT);

  pinMode(PIN_TEST_BTN, INPUT_PULLUP);
  pinMode(PIN_RESET_BTN, INPUT_PULLUP);
  pinMode(PIN_IR_SENSOR, INPUT);

  // Default initial states
  digitalWrite(PIN_GREEN_LED, HIGH);
  digitalWrite(PIN_RED_LED, LOW);
  noTone(PIN_BUZZER);
  digitalWrite(PIN_BUZZER, LOW);
  digitalWrite(PIN_IR_TX, LOW);

  // Hardware confirmation audio chirp on boot
  playStartupChirp();
}

void playStartupChirp() {
  tone(PIN_BUZZER, 2400, 80);
  delay(100);
  noTone(PIN_BUZZER);
  delay(40);
  tone(PIN_BUZZER, 3000, 90);
  delay(110);
  noTone(PIN_BUZZER);
  digitalWrite(PIN_BUZZER, LOW);
}

void setLEDs(bool greenOn, bool redOn) {
  digitalWrite(PIN_GREEN_LED, greenOn ? HIGH : LOW);
  digitalWrite(PIN_RED_LED, redOn ? HIGH : LOW);
}

bool isBuzzerActive() {
  return buzzerAllowed;
}

void setBuzzer(bool on) {
  if (on) {
    buzzerAllowed = true;
    buzzerStartTime = millis();
  } else {
    buzzerAllowed = false;
    noTone(PIN_BUZZER);
    digitalWrite(PIN_BUZZER, LOW);
  }
}

void updateBuzzerAlert() {
  if (!buzzerAllowed) {
    noTone(PIN_BUZZER);
    digitalWrite(PIN_BUZZER, LOW);
    return;
  }

  // Safety cutoff prevents continuous buzzer blaring due to firmware hangs
  if (millis() - buzzerStartTime > BUZZER_AUTO_CUTOFF_MS) {
    buzzerAllowed = false;
    noTone(PIN_BUZZER);
    digitalWrite(PIN_BUZZER, LOW);
    return;
  }

  // Dual-frequency alarm cadence (supports both active and passive buzzers)
  unsigned long cycleTime = (millis() - buzzerStartTime) % 500;
  if (cycleTime < 120) {
    tone(PIN_BUZZER, 2800);
  } else if (cycleTime < 200) {
    noTone(PIN_BUZZER);
    digitalWrite(PIN_BUZZER, LOW);
  } else if (cycleTime < 320) {
    tone(PIN_BUZZER, 2200);
  } else {
    noTone(PIN_BUZZER);
    digitalWrite(PIN_BUZZER, LOW);
  }
}

bool isTestButtonPressed() {
  static unsigned long lastDebounceTime = 0;
  static bool lastState = HIGH;
  bool reading = digitalRead(PIN_TEST_BTN);

  if (reading != lastState) {
    lastDebounceTime = millis();
  }
  if ((millis() - lastDebounceTime) > 40) {
    if (reading == LOW && lastState == HIGH) {
      lastState = reading;
      return true;
    }
  }
  lastState = reading;
  return false;
}

bool isResetButtonPressed() {
  static unsigned long lastDebounceTime = 0;
  static bool lastState = HIGH;
  bool reading = digitalRead(PIN_RESET_BTN);

  if (reading != lastState) {
    lastDebounceTime = millis();
  }
  if ((millis() - lastDebounceTime) > 40) {
    if (reading == LOW && lastState == HIGH) {
      lastState = reading;
      return true;
    }
  }
  lastState = reading;
  return false;
}

bool isIRObjectDetected() {
  static unsigned long lastIRDebounce = 0;
  static bool debouncedState = false;

  int raw = digitalRead(PIN_IR_SENSOR);
  bool detected = (raw == LOW);

  if (detected != debouncedState) {
    if (millis() - lastIRDebounce > 80) {
      debouncedState = detected;
      lastIRDebounce = millis();
    }
  } else {
    lastIRDebounce = millis();
  }

  return debouncedState;
}

int readIRSensorRaw() {
  return digitalRead(PIN_IR_SENSOR);
}
