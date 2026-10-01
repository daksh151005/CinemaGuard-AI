/*
 * CinemaGuard AI — Master ESP32 Hardware Alert Controller
 * Synchronized with Raspberry Pi 4 Edge Computer over USB Serial (115200 baud).
 */

#include "hardware.h"
#include "protocol.h"
#include "display_manager.h"

// System state
SystemState currentState = STATE_BOOT;
DisplayManager displayMgr;

// Heartbeat Watchdog
unsigned long lastHeartbeatRx = 0;
const unsigned long HEARTBEAT_TIMEOUT_MS = 6000;
unsigned long lastStatusTx = 0;

// Current Alert Context
String currentEventId = "";
String currentSeat = "NONE";
String currentDevice = "NONE";
float currentConf = 0.0;

void setSystemState(SystemState newState) {
  if (currentState == newState && newState != STATE_ALERT) return;
  currentState = newState;

  switch (currentState) {
    case STATE_READY:
      setLEDs(true, false);   // Green ON, Red OFF
      setBuzzer(false);
      displayMgr.showReadyScreen();
      break;

    case STATE_MONITORING:
      setLEDs(true, false);
      setBuzzer(false);
      displayMgr.showMonitoringScreen();
      break;

    case STATE_DETECTION_CANDIDATE:
      setLEDs(true, true);    // Both LEDs indicate verification
      setBuzzer(false);
      displayMgr.showCandidateScreen(currentSeat);
      break;

    case STATE_ALERT:
      setLEDs(false, true);   // Green OFF, Red ON
      setBuzzer(true);        // Pulsing buzzer
      displayMgr.showAlertScreen(currentEventId, currentSeat, currentDevice, currentConf);
      break;

    case STATE_RESETTING:
      setLEDs(true, false);
      setBuzzer(false);
      displayMgr.showResetScreen();
      delay(400);
      setSystemState(STATE_READY);
      break;

    case STATE_COMMUNICATION_LOST:
      setLEDs(false, true);
      setBuzzer(false);       // Never sound continuous buzzer on comms lost!
      displayMgr.showCommLostScreen();
      break;

    case STATE_ERROR:
      setLEDs(false, true);
      setBuzzer(false);
      displayMgr.showErrorScreen("SYS_FAULT");
      break;

    default:
      break;
  }

  // Echo state change back to Pi
  sendStatus(currentState, isIRObjectDetected());
}

void setup() {
  hardwareInit();
  protocolInit(115200);

  setSystemState(STATE_INITIALIZING);
  if (!displayMgr.init()) {
    sendError("DISPLAY_INIT_PARTIAL");
  }

  delay(600);
  lastHeartbeatRx = millis();
  setSystemState(STATE_READY);
}

void loop() {
  unsigned long now = millis();

  // 1. Process inbound JSON Lines messages from Raspberry Pi
  InboundMessage inMsg;
  if (readInboundMessage(inMsg)) {
    lastHeartbeatRx = now;

    if (inMsg.type == "alert") {
      currentEventId = inMsg.event_id;
      currentSeat = inMsg.seat;
      currentDevice = inMsg.device;
      currentConf = inMsg.confidence;
      setSystemState(STATE_ALERT);
      if (!inMsg.buzzer) {
        setBuzzer(false);
      }
    } else if (inMsg.type == "buzzer") {
      setBuzzer(inMsg.buzzer);
    } else if (inMsg.type == "system") {
      setSystemState(stringToState(inMsg.state));
    } else if (inMsg.type == "reset") {
      setSystemState(STATE_RESETTING);
    } else if (inMsg.type == "heartbeat") {
      sendHeartbeat();
    }
  }

  // 2. Heartbeat Watchdog Check
  if (currentState != STATE_COMMUNICATION_LOST && (now - lastHeartbeatRx > HEARTBEAT_TIMEOUT_MS)) {
    setSystemState(STATE_COMMUNICATION_LOST);
  }

  // 3. Check Optical IR Sensor state changes
  bool irDetected = isIRObjectDetected();
  static bool lastIRState = false;
  static unsigned long lastIRTx = 0;
  if (irDetected != lastIRState && (now - lastIRTx > 150)) {
    lastIRState = irDetected;
    lastIRTx = now;
    sendIREvent(irDetected, readIRSensorRaw());
  }

  // 4. Handle Physical Hardware Buttons
  if (isTestButtonPressed()) {
    sendButtonEvent("TEST");
    // Local fallback test alert if Pi is offline
    if (currentState == STATE_COMMUNICATION_LOST || currentState == STATE_READY) {
      currentEventId = "LOCAL-TEST";
      currentSeat = "A1";
      currentDevice = "cell_phone";
      currentConf = 0.99;
      setSystemState(STATE_ALERT);
    }
  }

  if (isResetButtonPressed()) {
    sendButtonEvent("RESET");
    setSystemState(STATE_RESETTING);
  }

  // 5. Update Pulsing Alert Buzzer if in ALERT state or commanded on
  if (currentState == STATE_ALERT || isBuzzerActive()) {
    updateBuzzerAlert();
  }

  // 6. Periodic status beacon (every 5 seconds)
  if (now - lastStatusTx > 5000) {
    lastStatusTx = now;
    sendStatus(currentState, irDetected);
  }
}
