"""
MockCamera: synthetic frames for development/testing when no real camera
is attached. Every frame is clearly watermarked — this must never be
mistaken for a real feed (spec section 7: never pretend mock is real).

RaspberryPiCamera: real implementation using picamera2, only importable
on an actual Pi. On a dev laptop this correctly raises CameraError rather
than silently falling back to something else.
"""
import time

import cv2
import numpy as np

from app.core.logging_config import get_logger
from app.services.camera_interface import CameraError, CameraInterface

logger = get_logger(__name__)


class MockCamera(CameraInterface):
    """
    Generates a synthetic frame with a moving rectangle (stand-in for a
    person) so the rest of the pipeline (preprocessing, detection stub,
    dashboard) has something non-trivial to render even with zero
    hardware attached.
    """

    def __init__(self, width: int = 1280, height: int = 720):
        self._width = width
        self._height = height
        self._running = False
        self._frame_count = 0

    def start(self) -> None:
        self._running = True
        self._frame_count = 0
        logger.info("MockCamera started (%sx%s) — SYNTHETIC FRAMES, NOT A REAL FEED", self._width, self._height)

    def read_frame(self) -> np.ndarray:
        if not self._running:
            raise CameraError("MockCamera is not started. Call start() first.")

        frame = np.full((self._height, self._width, 3), (30, 25, 20), dtype=np.uint8)

        # Moving rectangle to simulate motion in the frame
        t = self._frame_count % 200
        x = int(50 + (self._width - 200) * (abs(t - 100) / 100))
        cv2.rectangle(frame, (x, self._height // 2 - 60), (x + 120, self._height // 2 + 60), (60, 60, 200), -1)

        cv2.putText(frame, "MOCK CAMERA - NO REAL FEED", (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255), 2)
        cv2.putText(frame, f"frame {self._frame_count}", (20, self._height - 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)

        self._frame_count += 1
        time.sleep(1 / 15)  # simulate ~15fps pacing
        return frame

    def stop(self) -> None:
        self._running = False
        logger.info("MockCamera stopped")

    def is_running(self) -> bool:
        return self._running

    @property
    def resolution(self) -> tuple[int, int]:
        return (self._width, self._height)


class RaspberryPiCamera(CameraInterface):
    """
    Real implementation for Raspberry Pi Camera Module 3 via picamera2.
    Only usable on actual Pi hardware with picamera2 installed — on a dev
    laptop this correctly fails fast with a clear error rather than
    pretending to work.
    """

    def __init__(self, resolution: tuple[int, int] = (1280, 720)):
        self._target_resolution = resolution
        self._picam = None
        self._running = False

    def start(self) -> None:
        try:
            from picamera2 import Picamera2  # type: ignore
        except ImportError as exc:
            raise CameraError(
                "picamera2 is not installed / not available on this machine. "
                "RaspberryPiCamera only works when running on actual Raspberry Pi "
                "hardware with the Pi camera stack installed. Use USB webcam, "
                "video file, or mock camera for development."
            ) from exc

        self._picam = Picamera2()
        config = self._picam.create_video_configuration(
            main={"size": self._target_resolution, "format": "RGB888"}
        )
        self._picam.configure(config)
        self._picam.start()
        self._running = True
        logger.info("Raspberry Pi camera started at %s", self._target_resolution)

    def read_frame(self) -> np.ndarray:
        if not self._running or self._picam is None:
            raise CameraError("RaspberryPiCamera is not started. Call start() first.")
        frame = self._picam.capture_array()
        return cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)

    def stop(self) -> None:
        if self._picam is not None:
            self._picam.stop()
            self._picam = None
        self._running = False
        logger.info("Raspberry Pi camera stopped")

    def is_running(self) -> bool:
        return self._running

    @property
    def resolution(self) -> tuple[int, int]:
        return self._target_resolution
