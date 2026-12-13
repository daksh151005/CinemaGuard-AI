"""
CinemaGuard AI — Central Camera Manager (Single Camera Owner)
Maintains absolute ownership of the camera hardware, serving raw frames to
the AI pipeline, live streaming server, and evidence capture system.
Zero camera contention / pipeline handler conflict guaranteed.
"""

from collections import deque
import logging
import os
import threading
import time
from typing import Dict, Optional, Tuple
import numpy as np

from .capture import BaseCaptureDevice, OpenCVCaptureDevice, Picamera2Device
try:
    from ..config.loader import get_config
except (ImportError, ValueError):
    try:
        from config.loader import get_config
    except ImportError:
        from CinemaGuardAI.config.loader import get_config


logger = logging.getLogger("cinemaguard.camera")


class CameraManager:
    """Singleton camera owner guaranteeing single process access to Picamera2."""

    _instance: Optional["CameraManager"] = None
    _init_lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        with cls._init_lock:
            if cls._instance is None:
                cls._instance = super(CameraManager, cls).__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self, config_override: Optional[Dict] = None):
        if getattr(self, "_initialized", False):
            return

        cfg = get_config()
        self.width = cfg.get("camera.width", 640)
        self.height = cfg.get("camera.height", 360)
        self.fps = cfg.get("camera.fps", 30)
        self.auto_reconnect = cfg.get("camera.auto_reconnect", True)
        self.reconnect_delay = cfg.get("camera.reconnect_delay_seconds", 3.0)

        # Resolve mock source path (0 / "0" / "webcam" for live webcam; or video path)
        mock_val = cfg.get("camera.mock_source", 0)
        if str(mock_val).strip() in ["0", "webcam"]:
            self.mock_source = 0
        else:
            self.mock_source = cfg.resolve_path(str(mock_val))

        self.device: Optional[BaseCaptureDevice] = None
        self.running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        # Frame states
        self.current_frame: Optional[np.ndarray] = None
        self.current_frame_id: int = 0
        self.current_timestamp: float = 0.0
        self.camera_status: str = "OFFLINE"  # OK | OFFLINE | ERROR

        # Measured telemetry
        self.measured_fps: float = 0.0
        self.dropped_frames: int = 0
        self._fps_history = deque(maxlen=30)
        self._last_frame_time = time.time()

        self._initialized = True

    def start(self) -> bool:
        """Starts the background camera acquisition loop."""
        with self._lock:
            if self.running:
                return True
            self.running = True

            # 1. Try native Picamera2 first (Raspberry Pi target)
            self.device = Picamera2Device(self.width, self.height, self.fps)
            if not self.device.open():
                logger.warning("Native Picamera2 unavailable. Falling back to OpenCV capture.")
                self.device = OpenCVCaptureDevice(self.mock_source, self.width, self.height, self.fps)
                if not self.device.open():
                    logger.error("Failed to initialize any camera capture device.")
                    self.camera_status = "ERROR"
                    self.running = False
                    return False

            self.camera_status = "OK"
            self._thread = threading.Thread(target=self._capture_loop, daemon=True, name="CameraCapture")
            self._thread.start()
            logger.info("Central CameraManager thread started successfully.")
            return True

    def _capture_loop(self) -> None:
        """Dedicated acquisition thread running at target FPS."""
        frame_interval = 1.0 / max(1, self.fps)
        while self.running:
            t0 = time.time()
            success, frame = self.device.read_frame()

            if success and frame is not None:
                with self._lock:
                    self.current_frame = frame
                    self.current_frame_id += 1
                    self.current_timestamp = t0
                    self.camera_status = "OK"

                # Measure actual FPS
                now = time.time()
                dt = now - self._last_frame_time
                self._last_frame_time = now
                if dt > 0:
                    self._fps_history.append(1.0 / dt)
                    self.measured_fps = round(sum(self._fps_history) / len(self._fps_history), 1)

            else:
                with self._lock:
                    self.dropped_frames += 1
                    self.camera_status = "DEGRADED"

                if self.auto_reconnect and self.running:
                    logger.warning("Camera read failed. Attempting reconnect...")
                    time.sleep(self.reconnect_delay)
                    with self._lock:
                        if self.device:
                            self.device.release()
                        self.device.open()

            # Maintain target framerate pacing
            elapsed = time.time() - t0
            sleep_duration = frame_interval - elapsed
            if sleep_duration > 0:
                time.sleep(sleep_duration)

    def get_latest_frame(self) -> Tuple[bool, Optional[np.ndarray], int, float]:
        """
        Thread-safe access to the newest captured frame.
        Returns: (is_valid, frame_ndarray, frame_id, timestamp)
        """
        with self._lock:
            if self.current_frame is None:
                return False, None, self.current_frame_id, self.current_timestamp
            # Return copy to avoid downstream race conditions
            return True, self.current_frame.copy(), self.current_frame_id, self.current_timestamp

    def get_telemetry(self) -> Dict:
        """Returns honest camera metrics."""
        with self._lock:
            return {
                "status": self.camera_status,
                "measured_fps": self.measured_fps,
                "target_fps": self.fps,
                "resolution": f"{self.width}x{self.height}",
                "total_frames": self.current_frame_id,
                "dropped_frames": self.dropped_frames,
                "driver": self.device.__class__.__name__ if self.device else "None"
            }

    def stop(self) -> None:
        """Stops the capture thread and releases camera hardware."""
        self.running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        with self._lock:
            if self.device:
                self.device.release()
                self.device = None
            self.camera_status = "OFFLINE"
        logger.info("CameraManager stopped and hardware released.")
