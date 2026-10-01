"""
Camera abstraction layer (spec section 6).

Core application code depends only on CameraInterface — never on a
concrete camera class. This is what lets the same MonitoringWorker (built
in a later phase) run against a laptop webcam today and a Raspberry Pi
Camera Module tomorrow with zero changes to detection/decision/seat code.
"""
from abc import ABC, abstractmethod

import numpy as np


class CameraError(Exception):
    """Raised when a camera cannot be opened or a frame cannot be read."""


class CameraInterface(ABC):
    """Every camera implementation must honor this contract."""

    @abstractmethod
    def start(self) -> None:
        """Open the underlying device/file. Must raise CameraError on failure —
        never silently succeed and then fail on read_frame()."""

    @abstractmethod
    def read_frame(self) -> np.ndarray:
        """Return one BGR frame as a numpy array. Raises CameraError if unavailable."""

    @abstractmethod
    def stop(self) -> None:
        """Release the device/file. Must be safe to call even if start() failed."""

    @abstractmethod
    def is_running(self) -> bool:
        ...

    @property
    @abstractmethod
    def resolution(self) -> tuple[int, int]:
        """(width, height) of frames this camera actually produces."""
