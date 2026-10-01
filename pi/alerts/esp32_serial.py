"""
CinemaGuard AI — ESP32 Hardware Serial Communicator
Transmits alerts, resets, and heartbeats to the ESP32 DevKit over USB Serial.
Handles auto-detection, reconnection, and graceful fallback to mock mode if disconnected.
"""

import glob
import logging
import threading
import time
from typing import Optional
import serial

logger = logging.getLogger("cinemaguard.alerts.esp32")


class ESP32Bridge:
    """Manages serial communication with the ESP32 alert hardware."""

    def __init__(self, port: Optional[str] = None, baudrate: int = 115200, timeout: float = 1.0):
        self.preferred_port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.ser: Optional[serial.Serial] = None
        self._lock = threading.RLock()
        self.is_connected = False
        self.active_port: Optional[str] = None
        self._running = True

        self.connect()

        # Background auto-reconnect worker
        self._reconnect_thread = threading.Thread(target=self._auto_reconnect_loop, daemon=True, name="ESP32Reconnect")
        self._reconnect_thread.start()

    def _auto_reconnect_loop(self):
        """Continuously probes for ESP32 connection in the background."""
        while self._running:
            time.sleep(3.0)
            if not self.is_connected and self._running:
                with self._lock:
                    port = self.find_port()
                    if port:
                        logger.info(f"ESP32 hardware detected at {port}. Auto-connecting...")
                        self.connect()

    def find_port(self) -> Optional[str]:
        """Auto-detects USB serial device path for ESP32 on Pi or Mac."""
        if self.preferred_port and glob.glob(self.preferred_port):
            return self.preferred_port

        # 1. Search via pyserial hardware identifiers (CP2102, CH340, FTDI, Espressif)
        try:
            import serial.tools.list_ports
            for p in serial.tools.list_ports.comports():
                desc = (p.description or "").lower()
                hwid = (p.hwid or "").lower()
                dev = p.device.lower()
                if any(k in desc or k in hwid for k in ["cp210", "ch340", "ch341", "uart", "espressif", "ft232", "usb serial"]):
                    return p.device
                if "ttyusb" in dev or "ttyacm" in dev or "usbserial" in dev:
                    return p.device
        except Exception as e:
            logger.debug(f"list_ports scan exception: {e}")

        # 2. Fallback to glob patterns
        patterns = [
            "/dev/ttyUSB*",
            "/dev/ttyACM*",
            "/dev/cu.usbserial*",
            "/dev/cu.wchusbserial*"
        ]
        for pattern in patterns:
            matches = glob.glob(pattern)
            if matches:
                return sorted(matches)[0]
        return None

    def connect(self) -> bool:
        """Attempts to open the serial port to the ESP32."""
        with self._lock:
            port = self.find_port()
            if not port:
                if not getattr(self, "_logged_disconnected", False):
                    logger.warning("ESP32 serial port not detected. Operating in simulated alert mode (auto-scanning).")
                    self._logged_disconnected = True
                self.is_connected = False
                self.active_port = None
                return False

            try:
                self.ser = serial.Serial(
                    port,
                    self.baudrate,
                    timeout=self.timeout,
                    rtscts=False,
                    dsrdtr=False
                )
                try:
                    self.ser.dtr = False
                    self.ser.rts = False
                except Exception:
                    pass

                time.sleep(1.5)  # Allow ESP32 bootloader / DTR reset to settle
                self.is_connected = True
                self.active_port = port
                self._logged_disconnected = False
                logger.info(f"Connected to ESP32 on {port} at {self.baudrate} baud")
                # Send initial reset to ensure green LED / ready state
                self._send_raw("RESET\n")
                return True
            except Exception as e:
                logger.error(f"Failed to connect to ESP32 on {port}: {e}")
                self.ser = None
                self.is_connected = False
                self.active_port = None
                return False

    def _send_raw(self, message: str) -> bool:
        """Sends raw string over serial."""
        if not self.ser or not self.is_connected:
            return False
        try:
            self.ser.write(message.encode("utf-8"))
            self.ser.flush()
            return True
        except Exception as e:
            logger.error(f"Serial write error: {e}. Flagging connection lost.")
            self.is_connected = False
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser = None
            return False

    def send_alert(self, seat: str, device: str, confidence: float) -> bool:
        """
        Sends an ALERT command to ESP32.
        Format: ALERT,<SEAT>,<DEVICE>,<CONFIDENCE>\n
        Example: ALERT,A3,PHONE,0.87\n
        """
        device_tag = "PHONE" if "phone" in device.lower() else "CAM"
        cmd = f"ALERT,{seat.upper()},{device_tag},{confidence:.2f}\n"
        with self._lock:
            if not self.is_connected:
                # Try reconnecting once
                self.connect()
            ok = self._send_raw(cmd)
            if ok:
                logger.info(f"Dispatched hardware alert to ESP32: {cmd.strip()}")
            else:
                logger.info(f"[SIMULATED] Hardware alert: {cmd.strip()}")
            return ok

    def send_reset(self) -> bool:
        """Sends RESET command to return ESP32 to READY state (Green ON, Red/Buzzer OFF)."""
        cmd = "RESET\n"
        with self._lock:
            if not self.is_connected:
                self.connect()
            ok = self._send_raw(cmd)
            if ok:
                logger.info("Sent RESET command to ESP32")
            else:
                logger.info("[SIMULATED] Sent RESET command to ESP32")
            return ok

    def close(self):
        """Closes the serial connection."""
        self._running = False
        with self._lock:
            if self.ser:
                try:
                    self.ser.close()
                except Exception:
                    pass
            self.ser = None
            self.is_connected = False
