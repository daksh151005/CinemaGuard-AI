"""
CinemaGuard AI — Abstract Detector Interface
Standard API for edge AI anti-piracy detection backends.
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Tuple
import numpy as np


class Detection:
    """Standardized detection object."""

    def __init__(
        self,
        class_name: str,
        confidence: float,
        bbox: Tuple[int, int, int, int],  # (x1, y1, x2, y2)
        timestamp: float,
        frame_id: int,
        track_id: Optional[int] = None
    ):
        self.class_name = class_name
        self.confidence = float(confidence)
        self.bbox = tuple(int(v) for v in bbox)
        self.timestamp = float(timestamp)
        self.frame_id = int(frame_id)
        self.track_id = track_id

    def to_dict(self) -> Dict:
        return {
            "class_name": self.class_name,
            "confidence": round(self.confidence, 3),
            "bbox": list(self.bbox),
            "timestamp": self.timestamp,
            "frame_id": self.frame_id,
            "track_id": self.track_id
        }

    @property
    def center(self) -> Tuple[float, float]:
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)

    @property
    def bottom_anchor(self) -> Tuple[float, float]:
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) / 2.0, float(y2))


class BaseDetector(ABC):
    """Abstract interface that all CinemaGuard detectors must implement."""

    @abstractmethod
    def load(self, model_path: str) -> bool:
        """Loads model weights/graph into runtime engine."""
        pass

    @abstractmethod
    def infer(self, frame: np.ndarray, frame_id: int, timestamp: float) -> List[Detection]:
        """Runs end-to-end inference and postprocessing on a frame."""
        pass

    @abstractmethod
    def get_model_info(self) -> Dict:
        """Returns metadata about the active detector and model."""
        pass
