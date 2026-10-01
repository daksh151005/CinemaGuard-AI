#ifndef DISPLAY_MANAGER_H
#define DISPLAY_MANAGER_H

#include <Arduino.h>
#include <Wire.h>
#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <Adafruit_ILI9341.h>
#include "hardware.h"

class DisplayManager {
public:
  DisplayManager();
  bool init();

  void showBootScreen();
  void showReadyScreen();
  void showMonitoringScreen();
  void showCandidateScreen(const String& seat);
  void showAlertScreen(const String& event_id, const String& seat, const String& device, float confidence);
  void showResetScreen();
  void showCommLostScreen();
  void showErrorScreen(const char* errorCode);

private:
  Adafruit_SSD1306 oled;
  Adafruit_ILI9341 tft;
  bool oledAvailable;
  bool tftAvailable;

  void drawTftHeader(const char* title, const char* badge, uint16_t badgeColor);
  void drawTftFooter(const char* leftText, const char* rightText);
  void drawSeatGrid(const String& activeSeat, bool isAlert);
};

#endif
