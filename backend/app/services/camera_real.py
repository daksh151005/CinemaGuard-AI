"""
Real camera implementations, both backed by cv2.VideoCapture.

USBWebcamCamera and VideoFileCamera share almost everything — OpenCV
treats an integer device index and a file path the same way — but they're
kept as distinct classes because they fail differently (a missing webcam
vs. a missing/corrupt file) and the spec calls them out as separate
source types (USB / VIDEO_FILE) with separate error messages expected in
the UI.
"""
import os
import time

import cv2
import numpy as np

from app.core.logging_config import get_logger
from app.services.camera_interface import CameraError, CameraInterface

logger = get_logger(__name__)


class USBWebcamCamera(CameraInterface):
    def __init__(self, source: str, target_fps: int = 15):
        self.source = source
        self.target_fps = target_fps
        self._cap: cv2.VideoCapture | None = None
        self._resolution = (0, 0)

    def start(self) -> None:
        try:
            device_index = int(self.source)
        except ValueError:
            device_index = self.source  # allow a device path string too

        self._cap = cv2.VideoCapture(device_index)
        if not self._cap.isOpened():
            self._cap = None
            raise CameraError(
                f"Could not open USB webcam at source='{self.source}'. "
                f"Is a webcam connected and not in use by another application?"
            )

        self._cap.set(cv2.CAP_PROP_FPS, self.target_fps)
        w = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self._resolution = (w, h)
        logger.info("USB webcam opened: source=%s resolution=%sx%s", self.source, w, h)

    def read_frame(self) -> np.ndarray:
        if self._cap is None or not self._cap.isOpened():
            raise CameraError("Webcam is not open. Call start() first.")
        ok, frame = self._cap.read()
        if not ok or frame is None:
            raise CameraError("Failed to read frame from webcam — device may have disconnected.")
        return frame

    def stop(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        logger.info("USB webcam released: source=%s", self.source)

    def is_running(self) -> bool:
        return self._cap is not None and self._cap.isOpened()

    @property
    def resolution(self) -> tuple[int, int]:
        return self._resolution


class VideoFileCamera(CameraInterface):
    """
    Plays a video file frame-by-frame, looping when it reaches the end —
    so a short demo clip can run indefinitely during a live demonstration
    without the monitoring worker needing to know it's not a live feed.
    """

    def __init__(self, source: str, loop: bool = True, target_fps: int = 15):
        self.source = source
        self.loop = loop
        self.target_fps = target_fps
        self._cap: cv2.VideoCapture | None = None
        self._resolution = (0, 0)
        self._frame_interval = 1.0 / target_fps if target_fps > 0 else 0
        self._last_read_time = 0.0

    def start(self) -> None:
        if not os.path.exists(self.source):
            raise CameraError(f"Video file not found: {self.source}")

        self._cap = cv2.VideoCapture(self.source)
        if not self._cap.isOpened():
            self._cap = None
            raise CameraError(f"Could not open video file (unsupported codec or corrupt file): {self.source}")

        w = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self._resolution = (w, h)
        logger.info("Video file opened: %s resolution=%sx%s", self.source, w, h)

    def read_frame(self) -> np.ndarray:
        if self._cap is None or not self._cap.isOpened():
            raise CameraError("Video file is not open. Call start() first.")

        # Throttle to target_fps so a fast video file doesn't flood the pipeline
        elapsed = time.time() - self._last_read_time
        if elapsed < self._frame_interval:
            time.sleep(self._frame_interval - elapsed)
        self._last_read_time = time.time()

        ok, frame = self._cap.read()
        if not ok or frame is None:
            if self.loop:
                self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = self._cap.read()
                if not ok or frame is None:
                    raise CameraError(f"Video file appears empty/unreadable: {self.source}")
            else:
                raise CameraError("End of video file reached.")
        return frame

    def stop(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        logger.info("Video file camera released: %s", self.source)

    def is_running(self) -> bool:
        return self._cap is not None and self._cap.isOpened()

    @property
    def resolution(self) -> tuple[int, int]:
        return self._resolution
