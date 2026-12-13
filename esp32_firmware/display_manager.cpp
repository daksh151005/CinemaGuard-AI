#include "display_manager.h"

// High-Tech Color Palette (16-bit 565 RGB)
#define CLR_DARK_BG      0x0000   // Pure Black
#define CLR_HEADER       0x0862   // Cyber Dark Navy
#define CLR_FOOTER       0x0841   // Deep Tech Charcoal
#define CLR_CARD_BG      0x0842   // Slate Card Background
#define CLR_BORDER       0x2124   // Subtle Grid Border
#define CLR_CYAN         0x07FF   // Neon Cyan
#define CLR_GREEN        0x07E0   // Neon Green
#define CLR_EMERALD      0x24C6   // Dark Tech Green
#define CLR_RED          0xF800   // High Alert Red
#define CLR_ORANGE       0xFD20   // Alert Orange
#define CLR_YELLOW       0xFFE0   // Warning Yellow
#define CLR_WHITE        0xFFFF   // Bright White
#define CLR_GRAY         0x7BEF   // Metallic Slate
#define CLR_DARK_GRAY    0x3186

// Display full landscape bounds (320px width x 240px height)
#define DISP_W           320
#define DISP_H           240

DisplayManager::DisplayManager()
  : oled(128, 64, &Wire, -1),
    tft(TFT_CS, TFT_DC, TFT_RST),
    oledAvailable(false),
    tftAvailable(false) {}

bool DisplayManager::init() {
  // 1. Initialize OLED (I2C)
  Wire.begin(OLED_SDA, OLED_SCL, 400000);
  if (oled.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR)) {
    oledAvailable = true;
    oled.clearDisplay();
    oled.setTextColor(SSD1306_WHITE);
    oled.setTextSize(1);
    oled.setCursor(10, 25);
    oled.println("CinemaGuard AI");
    oled.display();
  }

  // 2. Initialize 2.8" SPI TFT (ILI9341)
  pinMode(TFT_CS, OUTPUT);
  digitalWrite(TFT_CS, HIGH);

  SPI.begin(TFT_CLK, TFT_MISO, TFT_MOSI, -1);
  tft.begin(20000000); // 20 MHz clean SPI
  tft.invertDisplay(false);

  // Clear memory planes across orientations to wipe any stale graphics
  tft.setRotation(1);
  tft.fillScreen(CLR_DARK_BG);
  tft.setRotation(3);
  tft.fillScreen(CLR_DARK_BG);

  // Set to Orientation 2 with full 320x240 physical dimensions
  tft.setPhysicalDimensions(2, DISP_W, DISP_H);
  tft.fillScreen(CLR_DARK_BG);
  tftAvailable = true;

  showBootScreen();
  return oledAvailable || tftAvailable;
}

void DisplayManager::drawTftHeader(const char* title, const char* badge, uint16_t badgeColor) {
  if (!tftAvailable) return;
  tft.fillScreen(CLR_DARK_BG);

  // Top Banner spanning full 320px width
  tft.fillRect(0, 0, DISP_W, 28, CLR_HEADER);
  tft.drawFastHLine(0, 28, DISP_W, CLR_CYAN);

  // Left Title
  tft.setTextColor(CLR_WHITE);
  tft.setTextSize(2);
  tft.setCursor(8, 6);
  tft.print(title);

  // Right Badge Pill
  if (badge != NULL && strlen(badge) > 0) {
    int badgeWidth = strlen(badge) * 6 + 14;
    int badgeX = DISP_W - badgeWidth - 8;
    tft.fillRoundRect(badgeX, 4, badgeWidth, 20, 4, badgeColor);
    tft.setTextColor((badgeColor == CLR_WHITE || badgeColor == CLR_YELLOW || badgeColor == CLR_GREEN) ? CLR_DARK_BG : CLR_WHITE);
    tft.setTextSize(1);
    tft.setCursor(badgeX + 7, 10);
    tft.print(badge);
  }
}

void DisplayManager::drawTftFooter(const char* leftText, const char* rightText) {
  if (!tftAvailable) return;

  // Footer bar spanning full 320px width at bottom y = 216..240
  tft.fillRect(0, 216, DISP_W, 24, CLR_FOOTER);
  tft.drawFastHLine(0, 215, DISP_W, CLR_BORDER);

  tft.setTextColor(CLR_WHITE);
  tft.setTextSize(1);
  tft.setCursor(8, 223);
  tft.print(leftText);

  if (rightText != NULL && strlen(rightText) > 0) {
    int rx = DISP_W - (strlen(rightText) * 6) - 8;
    tft.setTextColor(CLR_CYAN);
    tft.setCursor(rx, 223);
    tft.print(rightText);
  }
}

void DisplayManager::drawSeatGrid(const String& activeSeat, bool isAlert) {
  if (!tftAvailable) return;

  // 12-Seat Auditorium Grid Container (spanning 320px width: x = 6..314, y = 33..105)
  tft.drawRoundRect(6, 33, DISP_W - 12, 72, 4, CLR_BORDER);
  tft.fillRect(8, 34, DISP_W - 16, 13, 0x1082);
  tft.setTextColor(CLR_CYAN);
  tft.setTextSize(1);
  tft.setCursor(14, 37);
  tft.print("AUDITORIUM SEATING GRID (12 MONITORED SEATS)");

  // 3 Rows (A, B, C) x 4 Columns (1, 2, 3, 4) spread evenly across 320px
  const char rows[3] = {'A', 'B', 'C'};
  for (int r = 0; r < 3; r++) {
    for (int c = 0; c < 4; c++) {
      String seatName = String(rows[r]) + String(c + 1);
      int sx = 14 + c * 74;
      int sy = 50 + r * 18;

      if (seatName == activeSeat) {
        uint16_t boxColor = isAlert ? CLR_RED : CLR_ORANGE;
        tft.fillRoundRect(sx, sy, 68, 16, 3, boxColor);
        tft.drawRoundRect(sx, sy, 68, 16, 3, CLR_WHITE);
        tft.setTextColor(CLR_WHITE);
        tft.setTextSize(1);
        tft.setCursor(sx + 26, sy + 4);
        tft.print(seatName);
      } else {
        tft.fillRoundRect(sx, sy, 68, 16, 3, CLR_CARD_BG);
        tft.drawRoundRect(sx, sy, 68, 16, 3, CLR_EMERALD);
        tft.setTextColor(CLR_GREEN);
        tft.setTextSize(1);
        tft.setCursor(sx + 26, sy + 4);
        tft.print(seatName);
      }
    }
  }
}

void DisplayManager::showBootScreen() {
  if (oledAvailable) {
    oled.clearDisplay();
    oled.setTextSize(1);
    oled.setCursor(5, 5);
    oled.println("CINEMAGUARD AI");
    oled.setCursor(5, 25);
    oled.println("BOOTING HARDWARE...");
    oled.display();
  }
  if (tftAvailable) {
    drawTftHeader("CINEMAGUARD", "BOOT", CLR_CYAN);

    tft.drawRoundRect(6, 34, DISP_W - 12, 174, 6, CLR_CYAN);
    tft.fillRoundRect(8, 36, DISP_W - 16, 170, 4, CLR_CARD_BG);

    tft.setTextColor(CLR_GREEN);
    tft.setTextSize(2);
    tft.setCursor(20, 46);
    tft.println("INITIALIZING SYSTEM");

    tft.setTextColor(CLR_WHITE);
    tft.setTextSize(1);
    tft.setCursor(20, 76);
    tft.println("AI Engine : YOLOv8 640p ONNX");
    tft.setCursor(20, 94);
    tft.println("Camera    : 30 FPS IMX708 High-Res");
    tft.setCursor(20, 112);
    tft.println("Interface : USB 115200 Baud Bi-Directional");
    tft.setCursor(20, 130);
    tft.println("Hardware  : Active Dual-Cadence Buzzer + LED");
    tft.setCursor(20, 148);
    tft.println("Theater   : 12-Seat Virtual Spatial Grid");

    tft.setTextColor(CLR_CYAN);
    tft.setCursor(20, 178);
    tft.println("CINEMAGUARD OS v2.0 READY");

    drawTftFooter("SYSTEM STARTING...", "ONLINE");
  }
}

void DisplayManager::showReadyScreen() {
  if (oledAvailable) {
    oled.clearDisplay();
    oled.setTextSize(1);
    oled.setCursor(5, 5);
    oled.println("CINEMAGUARD AI");
    oled.drawLine(0, 16, 128, 16, SSD1306_WHITE);
    oled.setTextSize(2);
    oled.setCursor(10, 26);
    oled.println("READY");
    oled.setTextSize(1);
    oled.setCursor(10, 50);
    oled.println("NO THREAT DETECTED");
    oled.display();
  }
  if (tftAvailable) {
    drawTftHeader("CINEMAGUARD", "ARMED", CLR_GREEN);

    // 1. Live Interactive Seat Grid on Top (spanning full width)
    drawSeatGrid("NONE", false);

    // 2. Status Telemetry Card Below Grid (spanning full width x = 6..314)
    tft.drawRoundRect(6, 110, DISP_W - 12, 100, 4, CLR_BORDER);
    tft.fillRoundRect(8, 112, DISP_W - 16, 96, 3, CLR_CARD_BG);

    // Green Status Banner centered
    tft.fillRoundRect(12, 116, DISP_W - 24, 20, 3, CLR_EMERALD);
    tft.setTextColor(CLR_WHITE);
    tft.setTextSize(2);
    tft.setCursor(80, 119);
    tft.print("SYSTEM ARMED");

    // Dual-column telemetry display
    tft.setTextColor(CLR_WHITE);
    tft.setTextSize(1);
    // Left column
    tft.setCursor(16, 144);
    tft.print("Surveillance : Active (30 FPS)");
    tft.setCursor(16, 162);
    tft.print("Vision AI    : YOLOv8 640p ONNX");
    tft.setCursor(16, 180);
    tft.print("Threat Status: 0 Detected");

    // Right column
    tft.setCursor(176, 144);
    tft.print("Grid   : 12 Calibrated");
    tft.setCursor(176, 162);
    tft.print("Sensor : Optical PIR B2");
    tft.setCursor(176, 180);
    tft.print("Status : ARM & SECURE");

    drawTftFooter("STANDBY: NO THREATS", "RPi 4 LINKED");
  }
}

void DisplayManager::showMonitoringScreen() {
  if (oledAvailable) {
    oled.clearDisplay();
    oled.setTextSize(1);
    oled.setCursor(5, 5);
    oled.println("CINEMAGUARD AI");
    oled.drawLine(0, 16, 128, 16, SSD1306_WHITE);
    oled.setTextSize(2);
    oled.setCursor(5, 26);
    oled.println("MONITORING");
    oled.setTextSize(1);
    oled.setCursor(5, 52);
    oled.println("AI INFERENCE ACTIVE");
    oled.display();
  }
  if (tftAvailable) {
    drawTftHeader("CINEMAGUARD", "SCANNING", CLR_CYAN);

    // Seat Grid
    drawSeatGrid("NONE", false);

    // Telemetry Card
    tft.drawRoundRect(6, 110, DISP_W - 12, 100, 4, CLR_BORDER);
    tft.fillRoundRect(8, 112, DISP_W - 16, 96, 3, CLR_CARD_BG);

    tft.fillRoundRect(12, 116, DISP_W - 24, 20, 3, 0x03B9);
    tft.setTextColor(CLR_WHITE);
    tft.setTextSize(2);
    tft.setCursor(68, 119);
    tft.print("SCANNING THEATER");

    tft.setTextColor(CLR_GREEN);
    tft.setTextSize(1);
    tft.setCursor(16, 144);
    tft.print("AI Inference : 30.0 FPS Live");
    tft.setCursor(176, 144);
    tft.print("Resolution: 640x360 Native");

    tft.setTextColor(CLR_WHITE);
    tft.setCursor(16, 162);
    tft.print("Target Class : Cellphone / Camera");
    tft.setCursor(176, 162);
    tft.print("Seats     : 12 Active");

    tft.setCursor(16, 180);
    tft.print("Filter Mode  : 5.0s Temporal Dwell");
    tft.setCursor(176, 180);
    tft.print("Buzzer    : Siren Armed");

    drawTftFooter("MONITORING AUDITORIUM", "STREAM ACTIVE");
  }
}

void DisplayManager::showCandidateScreen(const String& seat) {
  if (oledAvailable) {
    oled.clearDisplay();
    oled.setTextSize(1);
    oled.setCursor(5, 5);
    oled.println("VERIFYING THREAT...");
    oled.setTextSize(2);
    oled.setCursor(10, 25);
    oled.print("SEAT: ");
    oled.println(seat);
    oled.display();
  }
  if (tftAvailable) {
    drawTftHeader("VERIFICATION", "CANDIDATE", CLR_ORANGE);

    // Highlight target seat in orange on grid
    drawSeatGrid(seat, false);

    // Verification Card
    tft.drawRoundRect(6, 110, DISP_W - 12, 100, 4, CLR_ORANGE);
    tft.fillRoundRect(8, 112, DISP_W - 16, 96, 3, CLR_CARD_BG);

    tft.fillRoundRect(12, 116, DISP_W - 24, 20, 3, CLR_ORANGE);
    tft.setTextColor(CLR_DARK_BG);
    tft.setTextSize(2);
    tft.setCursor(72, 119);
    tft.print("TARGET CANDIDATE");

    tft.setTextColor(CLR_YELLOW);
    tft.setTextSize(1);
    tft.setCursor(16, 144);
    tft.print("Suspect Seat : ");
    tft.setTextColor(CLR_WHITE);
    tft.setTextSize(2);
    tft.print(seat);

    tft.setTextSize(1);
    tft.setTextColor(CLR_YELLOW);
    tft.setCursor(16, 166);
    tft.println("Analyzing Dwell Time (5.0s buffer)...");
    tft.setTextColor(CLR_WHITE);
    tft.setCursor(16, 184);
    tft.println("Sensor Fusion: Optical Motion + Vision AI Confirmed");

    drawTftFooter("DWELL VERIFICATION IN PROGRESS", "HOLDING");
  }
}

void DisplayManager::showAlertScreen(const String& event_id, const String& seat, const String& device, float confidence) {
  if (oledAvailable) {
    oled.clearDisplay();
    oled.setTextSize(1);
    oled.setCursor(5, 5);
    oled.println("! PIRACY ALERT !");
    oled.drawLine(0, 16, 128, 16, SSD1306_WHITE);
    oled.setTextSize(2);
    oled.setCursor(10, 22);
    oled.print("SEAT: ");
    oled.println(seat);
    oled.setTextSize(1);
    oled.setCursor(10, 42);
    oled.print("DEVICE: ");
    oled.println(device);
    oled.setCursor(10, 54);
    oled.print("CONF: ");
    oled.print((int)(confidence * 100));
    oled.println("%");
    oled.display();
  }
  if (tftAvailable) {
    drawTftHeader("! PIRACY ALERT !", "BREACH", CLR_RED);

    // Highlight breached seat in flashing Red
    drawSeatGrid(seat, true);

    // Alert Breach Card
    tft.drawRoundRect(6, 110, DISP_W - 12, 100, 4, CLR_RED);
    tft.fillRoundRect(8, 112, DISP_W - 16, 96, 3, CLR_CARD_BG);

    tft.fillRoundRect(12, 116, DISP_W - 24, 20, 3, CLR_RED);
    tft.setTextColor(CLR_WHITE);
    tft.setTextSize(2);
    tft.setCursor(68, 119);
    tft.print("BREACH CONFIRMED");

    tft.setTextColor(CLR_WHITE);
    tft.setTextSize(1);
    tft.setCursor(16, 142);
    tft.print("Incident ID  : ");
    tft.setTextColor(CLR_YELLOW);
    tft.println(event_id);

    tft.setTextColor(CLR_WHITE);
    tft.setCursor(16, 158);
    tft.print("Breach Seat  : ");
    tft.setTextColor(CLR_RED);
    tft.setTextSize(2);
    tft.print(seat);

    tft.setTextSize(1);
    tft.setTextColor(CLR_WHITE);
    tft.setCursor(16, 178);
    tft.print("Device Type  : ");
    tft.setTextColor(CLR_CYAN);
    tft.println(device);

    tft.setTextColor(CLR_WHITE);
    tft.setCursor(16, 194);
    tft.print("Confidence   : ");
    tft.setTextColor(CLR_GREEN);
    tft.print((int)(confidence * 100));
    tft.println("% (VERIFIED THREAT)");

    drawTftFooter("PRESS RESET BUTTON TO CLEAR", "BUZZER ON");
  }
}

void DisplayManager::showResetScreen() {
  if (oledAvailable) {
    oled.clearDisplay();
    oled.setTextSize(1);
    oled.setCursor(5, 5);
    oled.println("CINEMAGUARD AI");
    oled.setTextSize(2);
    oled.setCursor(10, 25);
    oled.println("RESETTING");
    oled.setTextSize(1);
    oled.setCursor(10, 50);
    oled.println("CLEARING ALERT...");
    oled.display();
  }
  if (tftAvailable) {
    drawTftHeader("CINEMAGUARD", "RESET", CLR_CYAN);

    tft.drawRoundRect(6, 34, DISP_W - 12, 174, 6, CLR_CYAN);
    tft.fillRoundRect(8, 36, DISP_W - 16, 170, 4, CLR_CARD_BG);

    tft.setTextColor(CLR_CYAN);
    tft.setTextSize(2);
    tft.setCursor(60, 60);
    tft.println("ALERT CLEARED");

    tft.setTextColor(CLR_WHITE);
    tft.setTextSize(1);
    tft.setCursor(30, 100);
    tft.println("Buzzer silenced.");
    tft.setCursor(30, 120);
    tft.println("Camera re-arming surveillance.");
    tft.setCursor(30, 140);
    tft.println("Audit log saved to SQLite DB.");

    tft.setTextColor(CLR_GREEN);
    tft.setCursor(30, 170);
    tft.println("STATUS: ALL CLEAR");

    drawTftFooter("SYSTEM RESETTING...", "READY");
  }
}

void DisplayManager::showCommLostScreen() {
  if (oledAvailable) {
    oled.clearDisplay();
    oled.setTextSize(1);
    oled.setCursor(5, 5);
    oled.println("COMMUNICATION");
    oled.setTextSize(2);
    oled.setCursor(10, 25);
    oled.println("LOST");
    oled.setTextSize(1);
    oled.setCursor(10, 50);
    oled.println("CHECK PI SERIAL LINK");
    oled.display();
  }
  if (tftAvailable) {
    drawTftHeader("SYSTEM WARNING", "OFFLINE", CLR_ORANGE);

    tft.drawRoundRect(6, 34, DISP_W - 12, 174, 6, CLR_ORANGE);
    tft.fillRoundRect(8, 36, DISP_W - 16, 170, 4, CLR_CARD_BG);

    tft.setTextColor(CLR_ORANGE);
    tft.setTextSize(2);
    tft.setCursor(50, 55);
    tft.println("HOST LINK LOST");

    tft.setTextColor(CLR_WHITE);
    tft.setTextSize(1);
    tft.setCursor(30, 90);
    tft.println("Heartbeat watchdog timed out.");
    tft.setCursor(30, 110);
    tft.println("No packet from Raspberry Pi 4.");
    tft.setCursor(30, 130);
    tft.println("Checking /dev/ttyUSB0 link...");
    tft.setCursor(30, 150);
    tft.println("Auto-reconnect standby.");

    tft.setTextColor(CLR_RED);
    tft.setCursor(30, 180);
    tft.println("FAILSAFE MODE ACTIVE");

    drawTftFooter("RECONNECTING WATCHDOG...", "WAITING FOR PI");
  }
}

void DisplayManager::showErrorScreen(const char* errorCode) {
  if (oledAvailable) {
    oled.clearDisplay();
    oled.setTextSize(1);
    oled.setCursor(5, 5);
    oled.println("SYSTEM ERROR");
    oled.setTextSize(2);
    oled.setCursor(10, 25);
    oled.println(errorCode);
    oled.display();
  }
  if (tftAvailable) {
    drawTftHeader("HARDWARE FAULT", "FAULT", CLR_RED);

    tft.drawRoundRect(6, 34, DISP_W - 12, 174, 6, CLR_RED);
    tft.fillRoundRect(8, 36, DISP_W - 16, 170, 4, CLR_CARD_BG);

    tft.setTextColor(CLR_RED);
    tft.setTextSize(2);
    tft.setCursor(50, 60);
    tft.println("SYSTEM ERROR");

    tft.setTextColor(CLR_WHITE);
    tft.setTextSize(1);
    tft.setCursor(30, 100);
    tft.print("Error Code: ");
    tft.setTextColor(CLR_YELLOW);
    tft.println(errorCode);

    tft.setTextColor(CLR_WHITE);
    tft.setCursor(30, 130);
    tft.println("Please inspect hardware pins");
    tft.setCursor(30, 150);
    tft.println("or restart the device.");

    drawTftFooter("SYSTEM DEGRADED", "ERROR");
  }
}
