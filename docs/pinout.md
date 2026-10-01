# CinemaGuard AI — Hardware Pinout & Wiring Specification

This document details the exact hardware pin configuration for the **ESP32-WROOM-32 DevKit** controller and peripherals.

---

## 1. 2.8" SPI TFT Display (ILI9341 240x320)

| Signal | ESP32 GPIO | Description |
| :--- | :--- | :--- |
| **TFT CS** | GPIO 5 | Chip Select (Active Low) |
| **TFT RESET** | GPIO 4 | Hardware Reset |
| **TFT DC** | GPIO 16 | Data / Command Select |
| **TFT MOSI** | GPIO 23 | SPI Master Out Slave In |
| **TFT MISO** | GPIO 19 | SPI Master In Slave Out |
| **TFT SCK** | GPIO 18 | SPI Clock |
| **TFT LED** | 3.3V | Backlight Power Supply |
| **TFT VCC** | 5V / 3.3V | Logic / Display Power |
| **TFT GND** | GND | Common Ground |

*Note: Touchscreen pins (T_CS, T_IRQ, T_CLK, etc.) are left disconnected.*

---

## 2. 0.96" I2C OLED Display (SSD1306 128x64)

| Signal | ESP32 GPIO | Description |
| :--- | :--- | :--- |
| **OLED SDA** | GPIO 21 | I2C Serial Data |
| **OLED SCL** | GPIO 22 | I2C Serial Clock |
| **OLED VCC** | 3.3V | I2C Power |
| **OLED GND** | GND | Common Ground |

*I2C Address: `0x3C`*

---

## 3. Status LEDs

| Component | ESP32 GPIO | Circuit Description |
| :--- | :--- | :--- |
| **Green LED** | GPIO 12 | GPIO 12 → 220Ω Resistor → Green LED Anode (+) → Cathode (-) → GND |
| **Red LED** | GPIO 13 | GPIO 13 → 220Ω Resistor → Red LED Anode (+) → Cathode (-) → GND |

---

## 4. Audible Alert Buzzer

| Component | ESP32 GPIO | Circuit Description |
| :--- | :--- | :--- |
| **Buzzer** | GPIO 14 | GPIO 14 → Buzzer (+) → Buzzer (-) → GND (Direct or via 2N2222 NPN Transistor driver) |

---

## 5. Control Buttons (Tactile Switches)

| Switch | ESP32 GPIO | Configuration |
| :--- | :--- | :--- |
| **TEST Button** | GPIO 27 | GPIO 27 → Push Button → GND (`INPUT_PULLUP` enabled) |
| **RESET Button** | GPIO 26 | GPIO 26 → Push Button → GND (`INPUT_PULLUP` enabled) |

---

## 6. Infrared (IR) Optical Subsystem

| Function | ESP32 GPIO | Description |
| :--- | :--- | :--- |
| **IR Transmitter (TX)** | GPIO 25 | GPIO 25 → 100Ω Resistor → 850nm/940nm IR LED → GND |
| **IR Receiver (RX)** | GPIO 34 | Input-only GPIO. GPIO 34 ← IR Demodulator / Phototransistor (with 10kΩ pull-up) |

---

## 7. Raspberry Pi ↔ ESP32 Interconnect

* **Physical Medium**: Direct USB Serial Cable (Micro-USB / USB-C to Raspberry Pi 4 USB 3.0/2.0 port).
* **Port**: `/dev/ttyUSB0` or `/dev/ttyACM0` (auto-detected via CP2102 / CH340 descriptors).
* **Baudrate**: `115200 bps`, 8 data bits, no parity, 1 stop bit (8N1).
* **Protocol Framing**: JSON Lines (`\n` terminated).
