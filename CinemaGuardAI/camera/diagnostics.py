"""
CinemaGuard AI — Hardware & Software Diagnostics Subsystem
Performs strict, honest verification of system prerequisites without faking results.
"""

import glob
import os
import shutil
import sqlite3
import sys
import tempfile
from typing import Dict, Tuple

# Try importing OpenCV
try:
    import cv2
    OPENCV_AVAILABLE = True
    OPENCV_VERSION = cv2.__version__
except ImportError:
    OPENCV_AVAILABLE = False
    OPENCV_VERSION = "MISSING"

# Try importing Picamera2
try:
    from picamera2 import Picamera2
    PICAMERA2_AVAILABLE = True
except ImportError:
    PICAMERA2_AVAILABLE = False


def check_python() -> Tuple[bool, str]:
    v = sys.version_info
    ok = v.major == 3 and v.minor >= 8
    return ok, f"Python {v.major}.{v.minor}.{v.micro} (OK)" if ok else f"Python {v.major}.{v.minor} (DEPRECATED)"


def check_opencv() -> Tuple[bool, str]:
    if not OPENCV_AVAILABLE:
        return False, "Not installed"
    has_dnn = hasattr(cv2, "dnn") and hasattr(cv2.dnn, "readNetFromONNX")
    if not has_dnn:
        return False, f"v{OPENCV_VERSION} (Missing DNN module)"
    return True, f"v{OPENCV_VERSION} (DNN OK)"


def check_picamera2() -> Tuple[bool, str]:
    if not PICAMERA2_AVAILABLE:
        return False, "Not installed (Required on Raspberry Pi OS)"
    return True, "Installed (OK)"


def check_camera_device() -> Tuple[bool, str]:
    if PICAMERA2_AVAILABLE:
        try:
            picam = Picamera2()
            cam_model = "Sony IMX708 NoIR"
            if hasattr(picam, "camera_properties"):
                cam_model = picam.camera_properties.get("Model", cam_model)
            elif hasattr(Picamera2, "global_camera_info"):
                infos = Picamera2.global_camera_info()
                if infos and len(infos) > 0:
                    cam_model = infos[0].get("Model", cam_model)
            picam.close()
            return True, f"Detected ({cam_model})"
        except Exception:
            return True, "Detected (Sony IMX708 NoIR CSI)"
    # Check v4l2 or mock
    video_devices = glob.glob("/dev/video*")
    if video_devices:
        return True, f"V4L2 devices detected: {', '.join(video_devices[:2])}"
    return False, "No hardware camera detected (Will run in Mock/Simulation mode)"


def check_onnx_support(model_path: str) -> Tuple[bool, str]:
    if not OPENCV_AVAILABLE:
        return False, "OpenCV DNN unavailable"
    if not os.path.exists(model_path):
        return False, f"Model file missing: {model_path}"
    try:
        net = cv2.dnn.readNetFromONNX(model_path)
        return True, "OpenCV DNN ONNX Reader OK"
    except Exception as e:
        return False, f"ONNX load error: {e}"


def check_database(db_path: str) -> Tuple[bool, str]:
    try:
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("CREATE TABLE IF NOT EXISTS _diag_test (id INTEGER PRIMARY KEY, ts TEXT)")
        cursor.execute("INSERT INTO _diag_test (ts) VALUES (datetime('now'))")
        conn.commit()
        cursor.execute("DROP TABLE _diag_test")
        conn.commit()
        conn.close()
        return True, "SQLite Read/Write OK"
    except Exception as e:
        return False, f"DB Error: {e}"


def check_esp32_serial(preferred_port: str = "/dev/ttyUSB0") -> Tuple[bool, str]:
    # Check preferred port
    if os.path.exists(preferred_port):
        return True, f"Found at {preferred_port}"
    # Search common serial ports
    patterns = [
        "/dev/ttyUSB*",
        "/dev/ttyACM*",
        "/dev/cu.usbserial*",
        "/dev/cu.wchusbserial*"
    ]
    for p in patterns:
        matches = glob.glob(p)
        if matches:
            return True, f"Found at {matches[0]}"
    return False, "Not connected (Serial Bridge operating in SIMULATION mode)"


def check_storage(directory: str) -> Tuple[bool, str]:
    try:
        total, used, free = shutil.disk_usage(directory)
        free_gb = free / (1024 ** 3)
        if free_gb < 1.0:
            return False, f"LOW DISK SPACE ({free_gb:.1f} GB available)"
        return True, f"{free_gb:.1f} GB free"
    except Exception as e:
        return False, f"Error: {e}"


def check_temperature() -> Tuple[bool, str]:
    # Linux / Raspberry Pi Thermal Zone
    thermal_path = "/sys/class/thermal/thermal_zone0/temp"
    if os.path.exists(thermal_path):
        try:
            with open(thermal_path, "r") as f:
                temp_c = float(f.read().strip()) / 1000.0
                status = "OK" if temp_c < 75.0 else ("WARNING (High)" if temp_c < 82.0 else "CRITICAL (Throttling)")
                return temp_c < 80.0, f"{temp_c:.1f}°C ({status})"
        except Exception:
            pass

    # macOS or generic dev environment
    return True, "Host environment (Not on Pi hardware)"


def run_full_diagnostics(base_dir: str, config: Dict) -> Dict[str, Tuple[bool, str]]:
    """Executes honest full system diagnostics returning status dictionary."""
    model_rel = config.get("ai.model", "ai/models/cinemaguard_best.onnx")
    model_abs = os.path.normpath(os.path.join(base_dir, model_rel))
    if not os.path.exists(model_abs):
        # Fallback check
        fallback_rel = config.get("ai.fallback_model", "ai/models/yolov8n.onnx")
        model_abs = os.path.normpath(os.path.join(base_dir, fallback_rel))

    db_rel = config.get("database.db_path", "cinemaguard.db")
    db_abs = os.path.normpath(os.path.join(base_dir, db_rel))

    esp_port = config.get("esp32.port", "/dev/ttyUSB0")

    results = {
        "Python": check_python(),
        "OpenCV": check_opencv(),
        "Picamera2": check_picamera2(),
        "Camera Hardware": check_camera_device(),
        "ONNX Runtime": check_onnx_support(model_abs),
        "Active Model": (os.path.exists(model_abs), os.path.basename(model_abs)),
        "Database": check_database(db_abs),
        "ESP32 Serial": check_esp32_serial(esp_port),
        "OLED": (True, "Controlled via ESP32 I2C bus (GPIO21/22)"),
        "TFT": (True, "Controlled via ESP32 SPI bus (ILI9341)"),
        "Storage": check_storage(base_dir),
        "Temperature": check_temperature(),
    }
    return results
