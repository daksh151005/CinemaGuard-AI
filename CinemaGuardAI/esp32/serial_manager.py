"""
CinemaGuard AI — ESP32 Serial Manager
Handles bidirectional JSON Lines transport, heartbeat monitoring, auto-reconnection,
and hardware button dispatch.
"""

from collections import deque
import glob
import logging
import threading
import time
from typing import Callable, Dict, List, Optional
import serial

from .protocol import SerialProtocol
try:
    from ..config.loader import get_config
except (ImportError, ValueError):
    try:
        from config.loader import get_config
    except ImportError:
        from CinemaGuardAI.config.loader import get_config

logger = logging.getLogger("cinemaguard.esp32")


class ESP32SerialManager:
    """Robust USB serial bridge with JSON Lines protocol and heartbeat watchdog."""

    def __init__(self, port: Optional[str] = None):
        cfg = get_config()
        self.cfg = cfg
        self.preferred_port = port or cfg.get("esp32.port", "/dev/ttyUSB0")
        self.baudrate = cfg.get("esp32.baudrate", 115200)
        self.timeout = cfg.get("esp32.timeout_seconds", 1.0)
        self.heartbeat_interval = cfg.get("esp32.heartbeat_seconds", 2.0)
        self.heartbeat_timeout = cfg.get("esp32.heartbeat_timeout_seconds", 6.0)
        self.auto_reconnect = cfg.get("esp32.auto_reconnect", True)

        self.ser: Optional[serial.Serial] = None
        self.is_connected = False
        self.active_port: Optional[str] = None
        self.esp32_state: str = "OFFLINE"
        self.last_heartbeat_rx = 0.0

        # Infrared (IR) Optical Presence Sensor state
        self.ir_enabled: bool = bool(cfg.get("esp32.ir_sensor.enabled", False))
        self.ir_sensor_active: bool = False
        self.last_ir_trigger_time: float = 0.0
        self.ir_seat_id: str = cfg.get("esp32.ir_sensor.seat_id", "B2")
        self.ir_callbacks: List[Callable[[bool], None]] = []

        # Buzzer Control (Default: True / Enabled)
        self.buzzer_enabled: bool = True

        self._lock = threading.RLock()
        self._running = False
        self._reader_thread: Optional[threading.Thread] = None
        self._heartbeat_thread: Optional[threading.Thread] = None

        # Callback hooks: fn(button_name: str)
        self.button_callbacks: List[Callable[[str], None]] = []
        self.status_callbacks: List[Callable[[str], None]] = []

        self.recent_logs = deque(maxlen=20)

    def register_button_callback(self, cb: Callable[[str], None]) -> None:
        self.button_callbacks.append(cb)

    def register_status_callback(self, cb: Callable[[str], None]) -> None:
        self.status_callbacks.append(cb)

    def register_ir_callback(self, cb: Callable[[bool], None]) -> None:
        self.ir_callbacks.append(cb)

    def set_simulated_ir_state(self, active: bool) -> None:
        """Allows testing sensor fusion via simulated IR trigger."""
        self.ir_sensor_active = active
        if active:
            self.last_ir_trigger_time = time.time()
        for cb in self.ir_callbacks:
            try:
                cb(active)
            except Exception as e:
                logger.error(f"Error in IR callback: {e}")


    def find_serial_port(self) -> Optional[str]:
        """Auto-detects USB serial device path for ESP32 on Linux/Pi or macOS."""
        if self.preferred_port and glob.glob(self.preferred_port):
            return self.preferred_port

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
            logger.debug(f"Port scan exception: {e}")

        patterns = ["/dev/ttyUSB*", "/dev/ttyACM*", "/dev/cu.usbserial*", "/dev/cu.wchusbserial*"]
        for pattern in patterns:
            matches = glob.glob(pattern)
            if matches:
                return sorted(matches)[0]
        return None

    def start(self) -> bool:
        with self._lock:
            if self._running:
                return True
            self._running = True

            self._connect()

            self._reader_thread = threading.Thread(target=self._reader_loop, daemon=True, name="ESP32Reader")
            self._reader_thread.start()

            self._heartbeat_thread = threading.Thread(target=self._heartbeat_loop, daemon=True, name="ESP32Heartbeat")
            self._heartbeat_thread.start()

            return True

    def _connect(self) -> bool:
        port = self.find_serial_port()
        if not port:
            self.is_connected = False
            self.active_port = None
            self.esp32_state = "SIMULATED"
            logger.info("ESP32 serial hardware not detected. Operating in high-fidelity SIMULATION mode.")
            return False

        try:
            self.ser = serial.Serial(port, self.baudrate, timeout=self.timeout)
            try:
                self.ser.dtr = False
                self.ser.rts = False
            except Exception:
                pass

            time.sleep(1.2)  # Settle bootloader reset
            self.is_connected = True
            self.active_port = port
            self.last_heartbeat_rx = time.time()
            self.esp32_state = "READY"
            logger.info(f"Connected to ESP32 on {port} at {self.baudrate} baud.")

            # Send initial READY handshake
            self.send_system_state("READY")
            return True
        except Exception as e:
            logger.error(f"Failed to open ESP32 serial port {port}: {e}")
            self.is_connected = False
            self.active_port = None
            self.esp32_state = "ERROR"
            return False

    def send_raw(self, message: str) -> bool:
        """Sends raw string terminating with newline."""
        self.recent_logs.append(f"TX: {message.strip()}")
        with self._lock:
            if not self.ser or not self.is_connected:
                # Log simulated packet
                logger.debug(f"[SIMULATED TX] -> {message.strip()}")
                return True
            try:
                self.ser.write(message.encode("utf-8"))
                self.ser.flush()
                return True
            except Exception as e:
                logger.error(f"Serial write error: {e}")
                self.is_connected = False
                return False

    def send_system_state(self, state: str) -> bool:
        cmd = SerialProtocol.encode_system_state(state)
        return self.send_raw(cmd)

    def send_alert(self, event_id: str, device: str, seat: str, confidence: float) -> bool:
        cmd = SerialProtocol.encode_alert(event_id, device, seat, confidence, buzzer=self.buzzer_enabled)
        return self.send_raw(cmd)

    def set_buzzer(self, enabled: bool) -> bool:
        self.buzzer_enabled = bool(enabled)
        logger.info(f"ESP32 hardware buzzer {'ENABLED' if self.buzzer_enabled else 'DISABLED'}")
        cmd = SerialProtocol.encode_buzzer(self.buzzer_enabled)
        return self.send_raw(cmd)

    def send_reset(self) -> bool:
        cmd = SerialProtocol.encode_reset()
        return self.send_raw(cmd)

    def _heartbeat_loop(self) -> None:
        """Sends heartbeat periodically and checks for ESP32 reply timeout."""
        while self._running:
            time.sleep(self.heartbeat_interval)
            if self.is_connected:
                self.send_raw(SerialProtocol.encode_heartbeat())

                # Auto-clear IR sensor if obstacle is removed (no trigger in 2.0s)
                if self.ir_sensor_active and (time.time() - self.last_ir_trigger_time > 2.0):
                    logger.debug("IR Sensor auto-cleared (obstacle removed)")
                    self.ir_sensor_active = False
                    for cb in self.ir_callbacks:
                        cb(False)

                # Check watchdog timeout
                if time.time() - self.last_heartbeat_rx > self.heartbeat_timeout:
                    logger.warning("ESP32 heartbeat response timeout. Flagging COMMUNICATION_LOST.")
                    self.esp32_state = "COMMUNICATION_LOST"
                    for cb in self.status_callbacks:
                        cb("COMMUNICATION_LOST")
            elif self.auto_reconnect:
                # Auto-reconnection probe
                with self._lock:
                    if not self.is_connected:
                        self._connect()

    def _reader_loop(self) -> None:
        """Continuously reads newline-delimited JSON messages from ESP32."""
        while self._running:
            if not self.ser or not self.is_connected:
                time.sleep(0.5)
                continue

            try:
                line = self.ser.readline().decode("utf-8", errors="replace").strip()
                if not line:
                    continue

                self.recent_logs.append(f"RX: {line}")
                ok, payload, err = SerialProtocol.decode_message(line)
                if not ok:
                    if err != "Bootloader noise":
                        logger.warning(f"Inbound serial error: {err} (line: {line})")
                    continue

                msg_type = payload.get("type")
                if msg_type == "heartbeat":
                    self.last_heartbeat_rx = time.time()
                elif msg_type == "status":
                    self.esp32_state = payload.get("state", "READY")
                    self.last_heartbeat_rx = time.time()
                    for cb in self.status_callbacks:
                        cb(self.esp32_state)
                    # Check if status packet contains ir_active
                    if self.ir_enabled and "ir_active" in payload:
                        ir_active = bool(payload["ir_active"])
                        if ir_active:
                            self.last_ir_trigger_time = time.time()
                        if ir_active != self.ir_sensor_active:
                            self.ir_sensor_active = ir_active
                            if ir_active:
                                logger.info(f"IR Sensor triggered! Target Seat: {self.ir_seat_id}")
                            for cb in self.ir_callbacks:
                                cb(ir_active)
                elif msg_type in ["ir_status", "ir_event"]:
                    self.last_heartbeat_rx = time.time()
                    self.esp32_state = "READY"
                    if self.ir_enabled:
                        ir_active = bool(payload.get("ir_active", payload.get("active", False)))
                        if ir_active:
                            self.last_ir_trigger_time = time.time()
                        if ir_active != self.ir_sensor_active:
                            self.ir_sensor_active = ir_active
                            if ir_active:
                                logger.info(f"Hardware IR Sensor event: TRIGGERED (Seat: {self.ir_seat_id})")
                            else:
                                logger.debug("Hardware IR Sensor event: CLEARED")
                            for cb in self.ir_callbacks:
                                cb(ir_active)
                elif msg_type == "button":
                    btn = payload.get("button")
                    logger.info(f"ESP32 hardware button pressed: {btn}")
                    for cb in self.button_callbacks:
                        cb(btn)
                elif msg_type == "error":
                    code = payload.get("code")
                    logger.error(f"ESP32 reported hardware error: {code}")

            except Exception as e:
                logger.error(f"Serial reader exception: {e}")
                with self._lock:
                    self.is_connected = False
                    if self.ser:
                        try:
                            self.ser.close()
                        except Exception:
                            pass
                        self.ser = None

    def get_status(self) -> Dict:
        return {
            "connected": self.is_connected,
            "port": self.active_port or "None (Simulated)",
            "baudrate": self.baudrate,
            "state": self.esp32_state,
            "last_heartbeat_rx": self.last_heartbeat_rx,
            "ir_sensor_active": self.ir_sensor_active,
            "last_ir_trigger": self.last_ir_trigger_time,
            "ir_seat": self.ir_seat_id,
            "buzzer_enabled": self.buzzer_enabled
        }

    def stop(self) -> None:
        self._running = False
        with self._lock:
            if self.ser:
                try:
                    self.ser.close()
                except Exception:
                    pass
                self.ser = None
            self.is_connected = False
            self.esp32_state = "OFFLINE"
