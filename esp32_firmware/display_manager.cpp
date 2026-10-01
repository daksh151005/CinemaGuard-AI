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

  // Standard True Landscape Mode: Full 320px width x 240px height
  tft.setRotation(1);
  tft.fillScreen(CLR_DARK_BG);
  tftAvailable = true;

  showBootScreen();
  return oledAvailable || tftAvailable;
}

void DisplayManager::drawTftHeader(const char* title, const char* badge, uint16_t badgeColor) {
  if (!tftAvailable) return;
  tft.fillScreen(CLR_DARK_BG);

  // Top Banner spanning entire 320px width
  tft.fillRect(0, 0, 320, 32, CLR_HEADER);
  tft.drawFastHLine(0, 32, 320, CLR_CYAN);

  // Left Title
  tft.setTextColor(CLR_WHITE);
  tft.setTextSize(2);
  tft.setCursor(8, 8);
  tft.print(title);

  // Right Badge Pill
  if (badge != NULL && strlen(badge) > 0) {
    int badgeWidth = strlen(badge) * 6 + 14;
    int badgeX = 312 - badgeWidth;
    tft.fillRoundRect(badgeX, 6, badgeWidth, 20, 4, badgeColor);
    tft.setTextColor((badgeColor == CLR_WHITE || badgeColor == CLR_YELLOW || badgeColor == CLR_GREEN) ? CLR_DARK_BG : CLR_WHITE);
    tft.setTextSize(1);
    tft.setCursor(badgeX + 7, 12);
    tft.print(badge);
  }
}

void DisplayManager::drawTftFooter(const char* leftText, const char* rightText) {
  if (!tftAvailable) return;
  // Footer Banner spanning entire 320px width
  tft.fillRect(0, 214, 320, 26, CLR_FOOTER);
  tft.drawFastHLine(0, 213, 320, CLR_BORDER);

  tft.setTextColor(CLR_WHITE);
  tft.setTextSize(1);
  tft.setCursor(10, 222);
  tft.print(leftText);

  if (rightText != NULL && strlen(rightText) > 0) {
    int rx = 310 - (strlen(rightText) * 6);
    tft.setTextColor(CLR_CYAN);
    tft.setCursor(rx, 222);
    tft.print(rightText);
  }
}

void DisplayManager::drawSeatGrid(const String& activeSeat, bool isAlert) {
  if (!tftAvailable) return;

  // Right Side Grid Container (X: 164, Y: 38, W: 150, H: 170)
  tft.drawRoundRect(164, 38, 150, 170, 6, CLR_BORDER);
  tft.fillRect(166, 40, 146, 20, 0x1082);
  tft.setTextColor(CLR_CYAN);
  tft.setTextSize(1);
  tft.setCursor(174, 46);
  tft.print("AUDITORIUM GRID");

  // 12 Seats: Rows A, B, C; Columns 1, 2, 3, 4
  const char rows[3] = {'A', 'B', 'C'};
  for (int r = 0; r < 3; r++) {
    for (int c = 0; c < 4; c++) {
      String seatName = String(rows[r]) + String(c + 1);
      int sx = 172 + c * 34;
      int sy = 68 + r * 44;

      if (seatName == activeSeat) {
        uint16_t boxColor = isAlert ? CLR_RED : CLR_ORANGE;
        tft.fillRoundRect(sx, sy, 30, 36, 4, boxColor);
        tft.drawRoundRect(sx, sy, 30, 36, 4, CLR_WHITE);
        tft.setTextColor(CLR_WHITE);
        tft.setTextSize(1);
        tft.setCursor(sx + 8, sy + 14);
        tft.print(seatName);
      } else {
        tft.fillRoundRect(sx, sy, 30, 36, 4, CLR_CARD_BG);
        tft.drawRoundRect(sx, sy, 30, 36, 4, CLR_EMERALD);
        tft.setTextColor(CLR_GREEN);
        tft.setTextSize(1);
        tft.setCursor(sx + 8, sy + 14);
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
    drawTftHeader("CINEMAGUARD AI", "BOOT", CLR_CYAN);

    tft.drawRoundRect(20, 52, 280, 148, 8, CLR_CYAN);
    tft.fillRoundRect(22, 54, 276, 144, 6, CLR_CARD_BG);

    tft.setTextColor(CLR_GREEN);
    tft.setTextSize(2);
    tft.setCursor(45, 72);
    tft.println("INITIALIZING SYSTEM");

    tft.setTextColor(CLR_WHITE);
    tft.setTextSize(1);
    tft.setCursor(45, 106);
    tft.println("- AI Engine       : YOLOv8 (640p ONNX)");
    tft.setCursor(45, 122);
    tft.println("- Camera Pipeline : 30 FPS IMX708");
    tft.setCursor(45, 138);
    tft.println("- Interface       : USB 115200 Baud");
    tft.setCursor(45, 154);
    tft.println("- Audio Buzzer    : Tone PWM Active");
    tft.setCursor(45, 170);
    tft.println("- Display Panel   : 2.8\" Full 320x240 Edge-to-Edge");

    drawTftFooter("CINEMAGUARD OS v2.0", "STARTING");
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
    drawTftHeader("CINEMAGUARD AI", "ARMED", CLR_GREEN);

    // Left Telemetry Card (X: 6, Y: 38, W: 152, H: 170)
    tft.drawRoundRect(6, 38, 152, 170, 6, CLR_BORDER);
    tft.fillRoundRect(8, 40, 148, 166, 4, CLR_CARD_BG);

    // Green status badge
    tft.fillRoundRect(16, 48, 132, 28, 4, CLR_EMERALD);
    tft.setTextColor(CLR_WHITE);
    tft.setTextSize(2);
    tft.setCursor(24, 54);
    tft.print("SYSTEM OK");

    tft.setTextColor(CLR_CYAN);
    tft.setTextSize(1);
    tft.setCursor(16, 88);
    tft.println("SURVEILLANCE ARMED");

    tft.setTextColor(CLR_WHITE);
    tft.setCursor(16, 106);
    tft.println("Camera Stream : 30 FPS");
    tft.setCursor(16, 122);
    tft.println("AI Detection  : 640p ONNX");
    tft.setCursor(16, 138);
    tft.println("Seating Grid  : 12 Monitored");
    tft.setCursor(16, 154);
    tft.println("PIR Sensor    : Seat B2 Ready");

    tft.setTextColor(CLR_GREEN);
    tft.setCursor(16, 176);
    tft.println("Threat Status : 0 Detected");

    // Right Auditorium Grid (X: 164, Y: 38, W: 150, H: 170)
    drawSeatGrid("NONE", false);

    drawTftFooter("SYSTEM ARMED & SECURE", "RPi 4 CONNECTED");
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
    drawTftHeader("CINEMAGUARD AI", "SCANNING", CLR_CYAN);

    // Left Telemetry Card
    tft.drawRoundRect(6, 38, 152, 170, 6, CLR_BORDER);
    tft.fillRoundRect(8, 40, 148, 166, 4, CLR_CARD_BG);

    // Scanning badge
    tft.fillRoundRect(16, 48, 132, 28, 4, 0x03B9);
    tft.setTextColor(CLR_WHITE);
    tft.setTextSize(2);
    tft.setCursor(20, 54);
    tft.print("SCANNING");

    tft.setTextColor(CLR_GREEN);
    tft.setTextSize(1);
    tft.setCursor(16, 88);
    tft.println("THEATER 1 ACTIVE");

    tft.setTextColor(CLR_WHITE);
    tft.setCursor(16, 106);
    tft.println("Vision AI    : 30 FPS Stream");
    tft.setCursor(16, 122);
    tft.println("Latency      : Nominal");
    tft.setCursor(16, 138);
    tft.println("Temporal     : 5.0s Dwell");
    tft.setCursor(16, 154);
    tft.println("Target Class : Cellphone/Cam");

    tft.setTextColor(CLR_CYAN);
    tft.setCursor(16, 176);
    tft.println("STANDBY FOR PIRACY");

    // Right Auditorium Grid
    drawSeatGrid("NONE", false);

    drawTftFooter("REAL-TIME SURVEILLANCE ACTIVE", "LIVE 30 FPS");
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
    drawTftHeader("TEMPORAL VERIFY", "CANDIDATE", CLR_ORANGE);

    // Left Card
    tft.drawRoundRect(6, 38, 152, 170, 6, CLR_ORANGE);
    tft.fillRoundRect(8, 40, 148, 166, 4, CLR_CARD_BG);

    tft.fillRoundRect(16, 48, 132, 28, 4, CLR_ORANGE);
    tft.setTextColor(CLR_DARK_BG);
    tft.setTextSize(2);
    tft.setCursor(18, 54);
    tft.print("VERIFYING");

    tft.setTextColor(CLR_YELLOW);
    tft.setTextSize(1);
    tft.setCursor(16, 88);
    tft.print("SUSPECT SEAT: ");
    tft.println(seat);

    tft.setTextColor(CLR_WHITE);
    tft.setCursor(16, 110);
    tft.println("Verifying 5.0s hold");
    tft.setCursor(16, 128);
    tft.println("Filtering false alarms");
    tft.setCursor(16, 146);
    tft.println("Visual AI persistence");

    // Dwell Bar
    tft.drawRect(16, 170, 132, 12, CLR_BORDER);
    tft.fillRect(18, 172, 85, 8, CLR_ORANGE);

    // Right Auditorium Grid highlighting suspect seat in Orange
    drawSeatGrid(seat, false);

    drawTftFooter("TEMPORAL VERIFICATION IN PROGRESS", "HOLDING");
  }
}

void DisplayManager::showAlertScreen(const String& event_id, const String& seat, const String& device, float confidence) {
  if (oledAvailable) {
    oled.clearDisplay();
    oled.fillRect(0, 0, 128, 16, SSD1306_WHITE);
    oled.setTextColor(SSD1306_BLACK);
    oled.setTextSize(1);
    oled.setCursor(12, 4);
    oled.println("! PIRACY ALERT !");

    oled.setTextColor(SSD1306_WHITE);
    oled.setTextSize(2);
    oled.setCursor(5, 22);
    oled.print("SEAT ");
    oled.println(seat);

    oled.setTextSize(1);
    oled.setCursor(5, 42);
    oled.print("DEV: ");
    oled.println(device);
    oled.setCursor(5, 54);
    oled.print("CONF: ");
    oled.print((int)(confidence * 100));
    oled.println("%");
    oled.display();
  }
  if (tftAvailable) {
    drawTftHeader("! PIRACY ALERT !", "BREACH", CLR_RED);

    // Left Alert Card
    tft.drawRoundRect(6, 38, 152, 170, 6, CLR_RED);
    tft.fillRoundRect(8, 40, 148, 166, 4, 0x2000); // Dark Crimson BG

    tft.fillRoundRect(16, 46, 132, 28, 4, CLR_RED);
    tft.setTextColor(CLR_WHITE);
    tft.setTextSize(2);
    tft.setCursor(18, 52);
    tft.print("RECORDING");

    tft.setTextColor(CLR_YELLOW);
    tft.setTextSize(2);
    tft.setCursor(16, 84);
    tft.print("SEAT: ");
    tft.println(seat);

    tft.setTextColor(CLR_WHITE);
    tft.setTextSize(1);
    tft.setCursor(16, 112);
    tft.print("ID: ");
    tft.println(event_id.length() > 0 ? event_id : "CG-ALERT");

    tft.setCursor(16, 130);
    tft.print("Device: ");
    tft.println(device);

    tft.setTextColor(CLR_CYAN);
    tft.setCursor(16, 148);
    tft.print("Confidence: ");
    tft.print((int)(confidence * 100));
    tft.println("%");

    tft.setTextColor(CLR_ORANGE);
    tft.setCursor(16, 170);
    tft.println("5.0s DWELL CONFIRMED");

    // Right Auditorium Grid highlighting culprit seat in Bright Red
    drawSeatGrid(seat, true);

    drawTftFooter("PRESS RESET BUTTON TO CLEAR", "BUZZER ACTIVE");
  }
}

void DisplayManager::showResetScreen() {
  if (oledAvailable) {
    oled.clearDisplay();
    oled.setTextSize(2);
    oled.setCursor(15, 20);
    oled.println("RESETTING");
    oled.display();
  }
  if (tftAvailable) {
    drawTftHeader("CINEMAGUARD AI", "RESET", CLR_CYAN);

    tft.drawRoundRect(20, 52, 280, 148, 8, CLR_CYAN);
    tft.fillRoundRect(22, 54, 276, 144, 6, CLR_CARD_BG);

    tft.setTextColor(CLR_WHITE);
    tft.setTextSize(2);
    tft.setCursor(45, 80);
    tft.println("ALERT CLEARED");

    tft.setTextColor(CLR_GREEN);
    tft.setTextSize(1);
    tft.setCursor(45, 120);
    tft.println("Operator acknowledged threat.");
    tft.setCursor(45, 140);
    tft.println("Hardware buzzer silenced. Returning to Ready...");

    drawTftFooter("SYSTEM RESETTING", "READY");
  }
}

void DisplayManager::showCommLostScreen() {
  if (oledAvailable) {
    oled.clearDisplay();
    oled.setTextSize(1);
    oled.setCursor(5, 10);
    oled.println("COMMUNICATION LOST");
    oled.setCursor(5, 30);
    oled.println("CHECK PI 4 SERIAL");
    oled.display();
  }
  if (tftAvailable) {
    drawTftHeader("SYSTEM WARNING", "OFFLINE", CLR_ORANGE);

    tft.drawRoundRect(20, 52, 280, 148, 8, CLR_ORANGE);
    tft.fillRoundRect(22, 54, 276, 144, 6, CLR_CARD_BG);

    tft.setTextColor(CLR_RED);
    tft.setTextSize(2);
    tft.setCursor(35, 75);
    tft.println("COMMUNICATION LOST");

    tft.setTextColor(CLR_WHITE);
    tft.setTextSize(1);
    tft.setCursor(35, 115);
    tft.println("- No heartbeat from Raspberry Pi 4");
    tft.setCursor(35, 135);
    tft.println("- Check USB Serial cable connection");
    tft.setCursor(35, 155);
    tft.println("- Auto-reconnect watchdog active...");

    drawTftFooter("RECONNECTING WATCHDOG...", "WAITING FOR PI");
  }
}

void DisplayManager::showErrorScreen(const char* errorCode) {
  if (oledAvailable) {
    oled.clearDisplay();
    oled.setTextSize(1);
    oled.setCursor(5, 10);
    oled.println("HARDWARE ERROR");
    oled.setCursor(5, 30);
    oled.println(errorCode);
    oled.display();
  }
  if (tftAvailable) {
    drawTftHeader("HARDWARE ERROR", "FAULT", CLR_RED);

    tft.drawRoundRect(20, 52, 280, 148, 8, CLR_RED);
    tft.fillRoundRect(22, 54, 276, 144, 6, CLR_CARD_BG);

    tft.setTextColor(CLR_RED);
    tft.setTextSize(2);
    tft.setCursor(45, 80);
    tft.println(errorCode);

    tft.setTextColor(CLR_WHITE);
    tft.setTextSize(1);
    tft.setCursor(45, 125);
    tft.println("Hardware controller degraded.");
    tft.setCursor(45, 145);
    tft.println("Inspect power and SPI connections.");

    drawTftFooter("SYSTEM DEGRADED", "ERROR");
  }
}
