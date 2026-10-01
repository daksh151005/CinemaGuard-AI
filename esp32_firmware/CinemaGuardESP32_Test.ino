/*
 * CinemaGuard AI — Standalone ESP32 Hardware Acceptance Test Firmware
 * Sequentially tests all peripherals without requiring the Raspberry Pi.
 * Tests:
 * 1. Green LED
 * 2. Red LED
 * 3. Buzzer (brief safe tone)
 * 4. OLED Display
 * 5. TFT Display
 * 6. TEST Button
 * 7. RESET Button
 * 8. IR TX
 * 9. IR RX
 * 10. Serial Communication Echo
 */

#include "hardware.h"
#include "display_manager.h"

DisplayManager displayMgr;

void setup() {
  hardwareInit();
  Serial.begin(115200);
  delay(1000);

  Serial.println("\n==========================================");
  Serial.println("  CINEMAGUARD ESP32 HARDWARE SELF TEST");
  Serial.println("==========================================\n");

  // Step 1 & 2: Status LEDs
  Serial.println("[TEST 1/10] Testing Green LED (GPIO 12)...");
  setLEDs(true, false);
  delay(1000);

  Serial.println("[TEST 2/10] Testing Red LED (GPIO 13)...");
  setLEDs(false, true);
  delay(1000);
  setLEDs(false, false);

  // Step 3: Buzzer test
  Serial.println("[TEST 3/10] Testing Buzzer (GPIO 14 - 300ms beep)...");
  digitalWrite(PIN_BUZZER, HIGH);
  delay(300);
  digitalWrite(PIN_BUZZER, LOW);
  delay(500);

  // Step 4 & 5: Displays
  Serial.println("[TEST 4 & 5/10] Testing OLED (I2C) & TFT (SPI)...");
  bool dispOk = displayMgr.init();
  if (dispOk) {
    Serial.println("  -> Displays Initialized Successfully.");
    displayMgr.showReadyScreen();
  } else {
    Serial.println("  -> [WARN] One or more displays failed to initialize.");
  }
  delay(1500);

  // Step 8 & 9: IR Subsystem
  Serial.println("[TEST 8 & 9/10] Testing IR TX (GPIO 25) & RX (GPIO 34)...");
  digitalWrite(PIN_IR_TX, HIGH);
  delay(50);
  int irState = digitalRead(PIN_IR_SENSOR);
  digitalWrite(PIN_IR_TX, LOW);
  Serial.print("  -> IR RX pin reading: ");
  Serial.println(irState);

  Serial.println("\n[TEST 6 & 7/10] Interactive Button Test:");
  Serial.println("  -> Press TEST button (GPIO 27)");
  Serial.println("  -> Press RESET button (GPIO 26)");
  Serial.println("Self-test loop running. Serial echo active.\n");

  setLEDs(true, false); // Return to nominal Green
}

void loop() {
  if (isTestButtonPressed()) {
    Serial.println(">>> TEST BUTTON PRESSED! Triggering test alert on screens & Red LED.");
    setLEDs(false, true);
    displayMgr.showAlertScreen("HW-TEST-01", "A01", "TEST_DEVICE", 0.99);
  }

  if (isResetButtonPressed()) {
    Serial.println(">>> RESET BUTTON PRESSED! Resetting to READY.");
    setLEDs(true, false);
    displayMgr.showReadyScreen();
  }

  if (Serial.available()) {
    String str = Serial.readStringUntil('\n');
    Serial.print("[ECHO]: ");
    Serial.println(str);
  }

  delay(20);
}
