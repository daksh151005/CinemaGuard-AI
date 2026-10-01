# CinemaGuard AI — Hardware Specification

## 1. Raspberry Pi 4 Edge Computer
- **Model**: Raspberry Pi 4 Model B Rev 1.5
- **RAM**: 2GB / 4GB LPDDR4
- **Storage**: 128GB SanDisk Extreme A2 MicroSD
- **Cooling**: Aluminum heatsink + 5V PWM active fan connected to GPIO 14/15 or 5V/GND rail.
- **Operating System**: Raspberry Pi OS 64-bit (Debian trixie / bookworm).

## 2. Camera Module
- **Model**: Raspberry Pi Camera Module 3 NoIR (Infrared Sensitive)
- **Sensor**: Sony IMX708
- **Resolution**: 4608 x 2592 (Native 12MP), streaming at 640x360 for high FPS low-power inference.
- **Lens**: Fixed focus with powered voice-coil autofocus actuator.
- **IR Filter**: Removed (NoIR) to allow illumination via invisible 850nm / 940nm IR LED floodlights.

## 3. ESP32-WROOM-32 DevKit
- **Microcontroller**: Dual-core Xtensa 32-bit LX6 @ 240MHz.
- **Serial Connection**: CP2102 / CH340 USB-UART bridge at 115200 baud.
- **Displays**:
  - 2.8" SPI TFT (ILI9341 240x320)
  - 0.96" I2C OLED (SSD1306 128x64, 0x3C)
- **Status Indicators**:
  - Green LED (GPIO 12 via 220Ω)
  - Red LED (GPIO 13 via 220Ω)
  - Active Buzzer (GPIO 14)
- **Tactile Inputs**:
  - TEST Button (GPIO 27 with INPUT_PULLUP)
  - RESET Button (GPIO 26 with INPUT_PULLUP)
- **Optical Sensors**:
  - IR TX (GPIO 25)
  - IR RX (GPIO 34)
