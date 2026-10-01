"""CinemaGuard AI ESP32 Hardware Subsystem"""

from .protocol import SerialProtocol
from .serial_manager import ESP32SerialManager
from .health import get_esp32_health

__all__ = ["SerialProtocol", "ESP32SerialManager", "get_esp32_health"]
