/*
 * CinemaGuard AI — ESP32 DevKit Hardware Alert Controller
 * 
 * Hardware Pin Mapping:
 * - TFT CS:     GPIO 5
 * - TFT RESET:  GPIO 4
 * - TFT DC:     GPIO 16
 * - TFT MOSI:   GPIO 23
 * - TFT MISO:   GPIO 19
 * - TFT SCK:    GPIO 18
 * 
 * - OLED SDA:   GPIO 21
 * - OLED SCL:   GPIO 22 (I2C address 0x3C)
 * 
 * - Green LED:  GPIO 12
 * - Red LED:    GPIO 13
 * - Buzzer:     GPIO 14 (Active 5V buzzer)
 * 
 * - TEST Btn:   GPIO 27 (INPUT_PULLUP)
 * - RESET Btn:  GPIO 26 (INPUT_PULLUP)
 * 
 * - IR Sensor:  GPIO 34 (Input-only, external pull-up)
 * - IR TX:      GPIO 25
 */

#include <Wire.h>
#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <Adafruit_ILI9341.h>

// --- Pin Definitions ---
#define PIN_GREEN_LED   12
#define PIN_RED_LED     13
#define PIN_BUZZER      14

#define PIN_TEST_BTN    27
#define PIN_RESET_BTN   26

#define PIN_IR_SENSOR   34
#define PIN_IR_TX       25

// TFT SPI Pins
#define TFT_CS          5
#define TFT_DC          16
#define TFT_RST         4
#define TFT_MOSI        23
#define TFT_MISO        19
#define TFT_CLK         18

// OLED Display (128x64 I2C)
#define SCREEN_WIDTH    128
#define SCREEN_HEIGHT   64
#define OLED_RESET      -1
#define OLED_ADDR       0x3C
Adafruit_SSD1306 oled(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);

// TFT Display (240x320 SPI ILI9341)
Adafruit_ILI9341 tft = Adafruit_ILI9341(TFT_CS, TFT_DC, TFT_RST);

// State Variables
enum SystemState { STATE_READY, STATE_ALERT };
SystemState currentState = STATE_READY;

String currentSeat = "NONE";
String currentDevice = "NONE";
String currentConf = "0%";

unsigned long lastBuzzerToggle = 0;
bool buzzerState = false;

// Function Prototypes
void setReadyState();
void setAlertState(String seat, String device, String conf);
void updateOLED();
void updateTFT();
void handleSerialCommands();
void handleButtons();

void setup() {
  Serial.begin(115200);
  delay(500);

  // Initialize GPIOs
  pinMode(PIN_GREEN_LED, OUTPUT);
  pinMode(PIN_RED_LED, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_IR_TX, OUTPUT);

  pinMode(PIN_TEST_BTN, INPUT_PULLUP);
  pinMode(PIN_RESET_BTN, INPUT_PULLUP);
  pinMode(PIN_IR_SENSOR, INPUT);

  digitalWrite(PIN_IR_TX, LOW);

  // Initialize OLED (I2C)
  Wire.begin(21, 22);
  if (!oled.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR)) {
    Serial.println(F("[WARN] OLED initialization failed."));
  } else {
    oled.clearDisplay();
    oled.display();
  }

  // Initialize TFT (SPI)
  // Run SPI at 20MHz for stability on breadboard wiring
  tft.begin(20000000);
  tft.setRotation(1); // Landscape 320x240
  tft.fillScreen(ILI9341_BLACK);

  // Initial State: READY
  setReadyState();
  Serial.println(F("CINEMAGUARD_ESP32_READY"));
}

void loop() {
  handleSerialCommands();
  handleButtons();

  // Buzzer pulsing during ALERT
  if (currentState == STATE_ALERT) {
    unsigned long now = millis();
    if (now - lastBuzzerToggle >= 250) {
      lastBuzzerToggle = now;
      buzzerState = !buzzerState;
      digitalWrite(PIN_BUZZER, buzzerState ? HIGH : LOW);
    }
  }

  delay(15);
}

void setReadyState() {
  currentState = STATE_READY;
  digitalWrite(PIN_GREEN_LED, HIGH);
  digitalWrite(PIN_RED_LED, LOW);
  digitalWrite(PIN_BUZZER, LOW);
  buzzerState = false;

  currentSeat = "--";
  currentDevice = "CLEAR";
  currentConf = "0%";

  updateOLED();
  updateTFT();
}

void setAlertState(String seat, String device, String conf) {
  currentState = STATE_ALERT;
  digitalWrite(PIN_GREEN_LED, LOW);
  digitalWrite(PIN_RED_LED, HIGH);

  currentSeat = seat;
  currentDevice = device;
  currentConf = conf;

  updateOLED();
  updateTFT();
}

void updateOLED() {
  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);

  if (currentState == STATE_READY) {
    oled.setTextSize(1);
    oled.setCursor(18, 8);
    oled.print(F("CINEMAGUARD AI"));

    oled.setTextSize(2);
    oled.setCursor(32, 28);
    oled.print(F("READY"));

    oled.setTextSize(1);
    oled.setCursor(14, 50);
    oled.print(F("MONITORING ACTIVE"));
  } else {
    oled.setTextSize(1);
    oled.setCursor(26, 4);
    oled.print(F("!! ALERT !!"));

    oled.setTextSize(2);
    oled.setCursor(8, 20);
    oled.print(F("SEAT: "));
    oled.print(currentSeat);

    oled.setTextSize(1);
    oled.setCursor(8, 44);
    oled.print(currentDevice);
    oled.print(F(" ("));
    oled.print(currentConf);
    oled.print(F(")"));
  }

  oled.display();
}

void updateTFT() {
  if (currentState == STATE_READY) {
    tft.fillScreen(ILI9341_BLACK);
    
    // Top banner
    tft.fillRect(0, 0, 320, 36, ILI9341_DARKCYAN);
    tft.setTextColor(ILI9341_WHITE);
    tft.setTextSize(2);
    tft.setCursor(20, 10);
    tft.print(F("CINEMAGUARD AI"));

    // Status box
    tft.drawRect(20, 56, 280, 150, ILI9341_GREEN);
    tft.drawRect(21, 57, 278, 148, ILI9341_GREEN);

    tft.setTextColor(ILI9341_GREEN);
    tft.setTextSize(3);
    tft.setCursor(95, 85);
    tft.print(F("READY"));

    tft.setTextSize(2);
    tft.setTextColor(ILI9341_WHITE);
    tft.setCursor(45, 135);
    tft.print(F("No Threat Detected"));

    tft.setTextSize(1);
    tft.setTextColor(ILI9341_LIGHTGREY);
    tft.setCursor(55, 175);
    tft.print(F("System Monitoring Live Auditorium"));

  } else {
    // Red alert theme
    tft.fillScreen(ILI9341_MAROON);

    tft.fillRect(0, 0, 320, 40, ILI9341_RED);
    tft.setTextColor(ILI9341_WHITE);
    tft.setTextSize(2);
    tft.setCursor(18, 12);
    tft.print(F("CRITICAL ALERT: PIRACY"));

    tft.drawRect(15, 52, 290, 168, ILI9341_YELLOW);

    tft.setTextSize(2);
    tft.setTextColor(ILI9341_YELLOW);
    tft.setCursor(30, 70);
    tft.print(F("SEAT IDENTIFIED:"));

    tft.setTextSize(4);
    tft.setTextColor(ILI9341_WHITE);
    tft.setCursor(110, 100);
    tft.print(currentSeat);

    tft.setTextSize(2);
    tft.setTextColor(ILI9341_CYAN);
    tft.setCursor(30, 150);
    tft.print(F("DEVICE: "));
    tft.print(currentDevice);

    tft.setTextSize(2);
    tft.setTextColor(ILI9341_LIGHTGREY);
    tft.setCursor(30, 180);
    tft.print(F("CONFIDENCE: "));
    tft.print(currentConf);
  }
}

void handleButtons() {
  // Test Button (GPIO27, active LOW)
  if (digitalRead(PIN_TEST_BTN) == LOW) {
    delay(50); // Debounce
    if (digitalRead(PIN_TEST_BTN) == LOW) {
      Serial.println(F("[BTN] TEST TRIGGERED"));
      setAlertState("A3", "PHONE", "91%");
      while (digitalRead(PIN_TEST_BTN) == LOW) delay(10);
    }
  }

  // Reset Button (GPIO26, active LOW)
  if (digitalRead(PIN_RESET_BTN) == LOW) {
    delay(50); // Debounce
    if (digitalRead(PIN_RESET_BTN) == LOW) {
      Serial.println(F("[BTN] RESET TRIGGERED"));
      setReadyState();
      while (digitalRead(PIN_RESET_BTN) == LOW) delay(10);
    }
  }
}

void handleSerialCommands() {
  if (!Serial.available()) return;

  String line = Serial.readStringUntil('\n');
  line.trim();
  if (line.length() == 0) return;

  if (line == "RESET" || line == "CLEAR") {
    setReadyState();
    Serial.println(F("OK_RESET"));
  } else if (line == "PING") {
    Serial.println(F("PONG"));
  } else if (line.startsWith("ALERT,")) {
    // Expected format: ALERT,<SEAT>,<DEVICE>,<CONFIDENCE>
    // Example: ALERT,A3,PHONE,0.87
    int firstComma = line.indexOf(',');
    int secondComma = line.indexOf(',', firstComma + 1);
    int thirdComma = line.indexOf(',', secondComma + 1);

    String seat = "UNKNOWN";
    String device = "PHONE";
    String conf = "85%";

    if (firstComma != -1 && secondComma != -1) {
      seat = line.substring(firstComma + 1, secondComma);
      if (thirdComma != -1) {
        device = line.substring(secondComma + 1, thirdComma);
        float confVal = line.substring(thirdComma + 1).toFloat();
        conf = String((int)(confVal * 100)) + "%";
      } else {
        device = line.substring(secondComma + 1);
      }
    }

    setAlertState(seat, device, conf);
    Serial.println(F("OK_ALERT"));
  }
}
