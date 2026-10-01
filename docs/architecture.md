# CinemaGuard AI — Architecture Specification

## 1. System Overview
CinemaGuard AI is an autonomous, synchronized edge-AI anti-piracy surveillance system designed for commercial movie theatres. It detects illicit recording devices (cell phones, camcorders) in extreme low-light environments without using biometric facial recognition.

## 2. Synchronization Architecture
The system unites three distinct computational tiers:
1. **Edge Computer**: Raspberry Pi 4 Model B (Broadcom BCM2711, 4x Cortex-A72 @ 1.8GHz, 2GB LPDDR4).
2. **Camera Sensor**: Raspberry Pi Camera Module 3 NoIR (Sony IMX708 12MP, 850nm IR sensitive, Wide FoV).
3. **Physical Controller**: ESP32-WROOM-32 DevKit managing dual SPI TFT & I2C OLED displays, status LEDs, buzzer, and tactile operator switches.

```
+-----------------------------------------------------------+
|                  IMX708 NoIR Sensor                       |
+-----------------------------+-----------------------------+
                              | CSI-2 (640x360 @ 30 FPS)
                              v
+-----------------------------------------------------------+
|              Central CameraManager (Pi 4)                 |
|            (Guarantees Single Camera Owner)               |
+--------------+------------------------------+-------------+
               |                              |
               v                              v
+------------------------------+  +-------------------------+
|    Asynchronous AI Worker    |  |   Flask Web Dashboard   |
|   OpenCV DNN / YOLOv8 ONNX   |  |   - Live MJPEG Stream   |
|   CLAHE Low-Light Enhancer   |  |   - REST API (/api/*)   |
|   Temporal K-of-N Tracker    |  |   - System Telemetry    |
+--------------+---------------+  +-------------------------+
               | Confirmed Threat
               v
+-----------------------------------------------------------+
|                 Geometric Seat Mapper                     |
|           Polygon Point-in-Polygon (Raycast)              |
+-----------------------------+-----------------------------+
                              | Seat ID / UNKNOWN
                              v
+-----------------------------------------------------------+
|             Central EventManager (Authority)              |
+------+----------------------+----------------------+------+
       |                      |                      |
       v                      v                      v
+--------------+      +---------------+      +--------------+
| SQLite DB    |      | Async Evidence|      | ESP32 Bridge |
| (cinemaguard)|      | (orig/annot)  |      | JSON Lines   |
+--------------+      +---------------+      +-------+------+
                                                     | USB Serial
                                                     v
                                             +--------------+
                                             | ESP32 DevKit |
                                             | TFT + OLED   |
                                             | LEDs + Buzzer|
                                             +--------------+
```

## 3. Single Source of Truth
Alert state is strictly controlled by `EventManager` on the Raspberry Pi:
- ESP32 displays and reflects states (`READY`, `MONITORING`, `ALERT`, `RESETTING`, `COMMUNICATION_LOST`).
- The ESP32 does not independently infer piracy.
- Physical `RESET` or `TEST` buttons on the ESP32 transmit JSON events to the Pi's `EventManager`, which then updates the DB, evidence, dashboard, and hardware indicators synchronously.
