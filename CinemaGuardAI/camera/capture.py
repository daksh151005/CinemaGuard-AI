"""
CinemaGuard AI — Camera Capture Low-Level Driver
Abstracts Picamera2 (IMX708 NoIR) and OpenCV VideoCapture fallbacks.
"""

import logging
import os
import time
from typing import Optional, Tuple
import cv2
import numpy as np

logger = logging.getLogger("cinemaguard.camera")


class BaseCaptureDevice:
    """Interface for camera capture devices."""

    def open(self) -> bool:
        raise NotImplementedError

    def read_frame(self) -> Tuple[bool, Optional[np.ndarray]]:
        raise NotImplementedError

    def release(self) -> None:
        raise NotImplementedError


class Picamera2Device(BaseCaptureDevice):
    """Native Picamera2 driver optimized for Sony IMX708 NoIR on Raspberry Pi 4."""

    def __init__(self, width: int = 640, height: int = 360, fps: int = 30):
        self.width = width
        self.height = height
        self.fps = fps
        self.picam2 = None

    def open(self) -> bool:
        try:
            from picamera2 import Picamera2
            self.picam2 = Picamera2()
            config = self.picam2.create_video_configuration(
                main={"size": (self.width, self.height), "format": "BGR888"},
                controls={"FrameDurationLimits": (int(1e6 / self.fps), int(1e6 / self.fps))}
            )
            self.picam2.configure(config)
            self.picam2.start()
            time.sleep(0.5)
            logger.info(f"Picamera2 successfully initialized (native BGR888): {self.width}x{self.height} @ {self.fps} FPS")
            return True
        except Exception as e:
            logger.error(f"Picamera2 failed to open: {e}")
            self.picam2 = None
            return False

    def read_frame(self) -> Tuple[bool, Optional[np.ndarray]]:
        if self.picam2 is None:
            return False, None
        try:
            bgr_frame = self.picam2.capture_array()
            return True, bgr_frame
        except Exception as e:
            logger.error(f"Picamera2 frame capture error: {e}")
            return False, None

    def release(self) -> None:
        if self.picam2:
            try:
                self.picam2.stop()
                self.picam2.close()
                logger.info("Picamera2 hardware released cleanly.")
            except Exception as e:
                logger.error(f"Error releasing Picamera2: {e}")
            self.picam2 = None


class OpenCVCaptureDevice(BaseCaptureDevice):
    """OpenCV VideoCapture driver for mock video files or V4L2 USB cameras."""

    def __init__(self, source: str, width: int = 640, height: int = 360, fps: int = 30):
        self.source = source
        self.width = width
        self.height = height
        self.fps = fps
        self.cap = None

    def open(self) -> bool:
        # Check if integer device index
        try:
            src = int(self.source)
        except (ValueError, TypeError):
            src = self.source

        # 1. Try specified source first
        if isinstance(src, int) or (isinstance(src, str) and os.path.exists(src)):
            self.cap = cv2.VideoCapture(src)
            if self.cap.isOpened():
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
                self.cap.set(cv2.CAP_PROP_FPS, self.fps)
                logger.info(f"OpenCV capture device opened: {self.source} ({self.width}x{self.height})")
                return True

        # 2. Try live local webcam (index 0)
        logger.info("Mock source unavailable or unset. Attempting live webcam (index 0)...")
        self.cap = cv2.VideoCapture(0)
        if self.cap.isOpened():
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            self.cap.set(cv2.CAP_PROP_FPS, self.fps)
            logger.info(f"OpenCV live webcam (index 0) opened successfully ({self.width}x{self.height})")
            return True

        # 3. Fallback to demo video if available
        demo_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "demo", "theatre_demo.mp4")
        if os.path.exists(demo_path):
            self.cap = cv2.VideoCapture(demo_path)
            if self.cap.isOpened():
                logger.info(f"OpenCV fallback demo video opened: {demo_path}")
                return True

        logger.warning(f"Unable to open OpenCV capture device: {self.source}. Creating synthetic theatre video feed.")
        return True

    def read_frame(self) -> Tuple[bool, Optional[np.ndarray]]:
        if self.cap is None or not self.cap.isOpened():
            # Generate synthetic low-light cinema frame with test card
            synthetic = np.zeros((self.height, self.width, 3), dtype=np.uint8)
            synthetic[:] = (15, 12, 10)  # Very dark cinema ambient
            cv2.putText(synthetic, "CINEMAGUARD SYNTHETIC FEED", (20, 40),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (50, 180, 50), 2)
            cv2.putText(synthetic, f"TS: {time.time():.3f}", (20, 80),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (100, 100, 100), 1)
            time.sleep(1.0 / self.fps)
            return True, synthetic

        ret, frame = self.cap.read()
        if not ret:
            # Loop video file for continuous mock testing
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ret, frame = self.cap.read()
            if not ret:
                return False, None

        if frame.shape[1] != self.width or frame.shape[0] != self.height:
            frame = cv2.resize(frame, (self.width, self.height))

        return True, frame

    def release(self) -> None:
        if self.cap:
            self.cap.release()
            self.cap = None
            logger.info("OpenCV capture device released.")
