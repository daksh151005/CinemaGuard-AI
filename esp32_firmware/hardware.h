#ifndef HARDWARE_H
#define HARDWARE_H

#include <Arduino.h>

// --- Pin Definitions ---
#define PIN_GREEN_LED   12
#define PIN_RED_LED     13
#define PIN_BUZZER      14

#define PIN_TEST_BTN    27
#define PIN_RESET_BTN   26

#define PIN_IR_SENSOR   34
#define PIN_IR_TX       25

// TFT SPI Pins (ILI9341 2.8" SPI Interface)
#define TFT_CS          5
#define TFT_DC          16
#define TFT_RST         4
#define TFT_MOSI        23
#define TFT_MISO        19
#define TFT_CLK         18

// OLED I2C Pins (SSD1306 128x64, 0x3C)
#define OLED_SDA        21
#define OLED_SCL        22
#define OLED_ADDR       0x3C

// Finite State Machine
enum SystemState {
  STATE_BOOT,
  STATE_INITIALIZING,
  STATE_READY,
  STATE_MONITORING,
  STATE_DETECTION_CANDIDATE,
  STATE_ALERT,
  STATE_RESETTING,
  STATE_ERROR,
  STATE_COMMUNICATION_LOST
};

const char* stateToString(SystemState state);
SystemState stringToState(const String& str);

void hardwareInit();
void playStartupChirp();
void setLEDs(bool greenOn, bool redOn);
void setBuzzer(bool on);
bool isBuzzerActive();
void updateBuzzerAlert();
bool isTestButtonPressed();
bool isResetButtonPressed();
bool isIRObjectDetected();
int readIRSensorRaw();

#endif
