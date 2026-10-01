# CinemaGuard AI — Real-Time Edge Anti-Piracy Surveillance System

CinemaGuard AI is an autonomous, synchronized edge-AI anti-piracy surveillance system engineered specifically for movie theatres. It synchronizes a **Raspberry Pi 4 edge computer**, a **Sony IMX708 NoIR Camera Module 3**, an **ESP32-WROOM-32 hardware alert controller**, and an **interactive animated web dashboard**.

---

## Key Hardware & Software Features

* **Zero-PyTorch Edge Inference**: Runs low-latency YOLOv8 ONNX models via multi-threaded OpenCV DNN on quad-core ARM Cortex-A72 CPU (~15.8 ms inference latency).
* **Single Camera Owner**: Dedicated `CameraManager` singleton guarantees absolute ownership of Picamera2, eliminating `"Pipeline handler in use by another process"` crashes.
* **Low-Light Contrast Enhancement**: Integrated LAB/CLAHE adaptive histogram equalization brings out backlit smartphone screens and cameras in dark cinema halls.
* **Temporal Threat Confirmation**: Requires multi-frame persistence (e.g. 3 hits in 2 seconds) and spatial IoU tracking to eliminate single-frame false alarms.
* **Geometric Seat Localization**: Uses ray-casting point-in-polygon containment (`cv2.pointPolygonTest`) to map phones to exact seats (e.g., `B12`). Strict `"UNKNOWN"` attribution if outside boundaries or ambiguous. Never guesses.
* **Physical ESP32 Controller**: Bidirectional JSON Lines serial protocol over USB controlling a 2.8" SPI TFT (ILI9341), 0.96" I2C OLED (SSD1306), status LEDs, pulsing buzzer, and physical TEST/RESET switches.
* **Animated Cyber-Surveillance Dashboard**: Dark cinema command center with live MJPEG stream, targeting reticles, real-time telemetry meters, threat cards, and an interactive canvas for visual seat calibration.
* **Audit Trail & Async Evidence**: Automatically captures `original.jpg`, `annotated.jpg`, and `metadata.json` in `evidence/YYYY/MM/<event_id>/` and persists events in SQLite.
* **Privacy By Design**: Strictly detects recording devices. Does **NOT** perform facial recognition or identity tracking.

---

## Hardware Pinout (ESP32-WROOM-32)

| Peripheral | Component | Pin / GPIO | Wiring Description |
| :--- | :--- | :--- | :--- |
| **2.8" SPI TFT** | ILI9341 240x320 | CS: GPIO 5, RST: GPIO 4, DC: GPIO 16, MOSI: GPIO 23, MISO: GPIO 19, SCK: GPIO 18 | SPI Bus |
| **0.96" I2C OLED**| SSD1306 128x64 | SDA: GPIO 21, SCL: GPIO 22 | I2C (Address 0x3C) |
| **Status LEDs** | Green LED | GPIO 12 | GPIO 12 → 220Ω → Green LED → GND |
| | Red LED | GPIO 13 | GPIO 13 → 220Ω → Red LED → GND |
| **Buzzer** | Active Buzzer | GPIO 14 | GPIO 14 → Buzzer (+) → GND |
| **Buttons** | TEST Button | GPIO 27 | GPIO 27 → Button → GND (INPUT_PULLUP) |
| | RESET Button | GPIO 26 | GPIO 26 → Button → GND (INPUT_PULLUP) |
| **Infrared** | IR TX / RX | TX: GPIO 25, RX: GPIO 34 | Optical detection |

---

## Directory Structure

```
CinemaGuardAI/
├── main.py                     # Master system orchestrator
├── config/                     # Modular YAML configurations
│   ├── config.yaml
│   ├── camera.yaml
│   ├── ai.yaml
│   ├── seats.yaml
│   └── esp32.yaml
├── camera/                     # Picamera2 single-owner driver
│   ├── manager.py
│   ├── capture.py
│   └── diagnostics.py
├── ai/                         # Edge AI inference & tracking
│   ├── detector.py
│   ├── yolo_detector.py
│   ├── tracker.py
│   ├── postprocess.py
│   └── models/
│       ├── cinemaguard_best.onnx (Custom Cinema Model)
│       └── yolov8n.onnx          (COCO POC Model)
├── seats/                      # Geometric seat localization
│   ├── layout.json
│   ├── seat_mapper.py
│   └── calibration.py
├── evidence/                   # Visual snapshots & JSON logs
├── alerts/                     # Single authority event manager
│   ├── event_manager.py
├── esp32/                      # USB serial bridge & JSON Lines
│   ├── serial_manager.py
│   ├── protocol.py
│   └── health.py
├── dashboard/                  # Flask web surveillance command center
│   ├── app.py
│   ├── routes.py
│   └── templates/
│       ├── index.html
│       └── calibration.html
├── database/                   # SQLite schema & persistence
│   ├── db.py
├── logs/                       # 5MB rotating logs (system, camera, ai, esp32, events)
├── tests/                      # Automated unit test suite
├── scripts/                    # Diagnostics, benchmark & deploy tools
├── requirements.txt
└── cinemaguard.service         # systemd daemon configuration
```

---

## Quick Start (Raspberry Pi 4)

### 1. Installation
```bash
git clone https://github.com/CinemaGuard/CinemaGuardAI.git
cd CinemaGuardAI
./scripts/install.sh
```

### 2. Run Diagnostics
```bash
python3 scripts/diagnostics.py
```

### 3. Launch Surveillance System
```bash
python3 main.py
```
Open in any browser: **`http://<raspberry-pi-ip>:8080`**

---

## ESP32 Firmware Upload
Open `esp32_firmware/CinemaGuardESP32.ino` in Arduino IDE or PlatformIO.
Select Board: **ESP32 Dev Module**.
Libraries required: `Adafruit_GFX`, `Adafruit_ILI9341`, `Adafruit_SSD1306`.
Compile and upload via USB.
