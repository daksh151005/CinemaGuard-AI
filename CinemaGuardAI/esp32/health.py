"""
CinemaGuard AI — ESP32 Health Checker
Exposes health telemetry for the dashboard and system monitoring.
"""

from typing import Dict
from .serial_manager import ESP32SerialManager


def get_esp32_health(manager: ESP32SerialManager) -> Dict:
    """Returns structured health telemetry for ESP32."""
    status = manager.get_status()
    is_healthy = status["connected"] or status["state"] == "SIMULATED"
    return {
        "healthy": is_healthy,
        "state": status["state"],
        "connected": status["connected"],
        "port": status["port"],
        "recent_traffic": list(manager.recent_logs)[-5:]
    }
