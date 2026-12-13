#ifndef DISPLAY_MANAGER_H
#define DISPLAY_MANAGER_H

#include <Arduino.h>
#include <Wire.h>
#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <Adafruit_ILI9341.h>
#include "hardware.h"

// Subclass to override Adafruit_GFX width/height bounds for full 320x240 coverage
class FixedILI9341 : public Adafruit_ILI9341 {
public:
  FixedILI9341(int8_t cs, int8_t dc, int8_t rst) : Adafruit_ILI9341(cs, dc, rst) {}
  void setPhysicalDimensions(uint8_t r, int16_t w, int16_t h) {
    setRotation(r);
    _width = w;
    _height = h;
  }
};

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
  FixedILI9341 tft;
  bool oledAvailable;
  bool tftAvailable;

  void drawTftHeader(const char* title, const char* badge, uint16_t badgeColor);
  void drawTftFooter(const char* leftText, const char* rightText);
  void drawSeatGrid(const String& activeSeat, bool isAlert);
};

#endif
