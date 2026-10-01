"""
CinemaGuard AI — Evidence Capture & Management System
Saves visual snapshots and JSON metadata when suspicious recording devices are detected.
Provides evidence indexing and retrieval for the dashboard gallery.
"""

import datetime
import json
import logging
import os
import time
from typing import Dict, List, Optional, Tuple
import cv2
import numpy as np

logger = logging.getLogger("cinemaguard.evidence")


class EvidenceManager:
    """Manages saving, indexing, and querying evidence records."""

    def __init__(self, evidence_dir: Optional[str] = None, cooldown_seconds: float = 4.0):
        if evidence_dir is None:
            evidence_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "evidence")
        self.evidence_dir = os.path.abspath(evidence_dir)
        self.cooldown_seconds = cooldown_seconds
        self.last_capture_time_by_seat: Dict[str, float] = {}
        os.makedirs(self.evidence_dir, exist_ok=True)
        logger.info(f"Evidence manager initialized at {self.evidence_dir}")

    def capture_evidence(
        self,
        frame: np.ndarray,
        seat: str,
        device: str,
        confidence: float,
        box: Tuple[int, int, int, int]
    ) -> Optional[Dict]:
        """
        Saves a snapshot image and metadata JSON if outside the cooldown period.
        
        Args:
            frame: Full frame to save (can be raw or annotated).
            seat: Assigned seat (e.g. 'A3' or 'UNKNOWN').
            device: Detected device class name ('cell phone', 'camera', etc.).
            confidence: Detection confidence (0.0 - 1.0).
            box: Bounding box tuple (x1, y1, x2, y2).
            
        Returns:
            Metadata dictionary if saved, or None if skipped due to cooldown.
        """
        now = time.time()
        last_time = self.last_capture_time_by_seat.get(seat, 0.0)
        if (now - last_time) < self.cooldown_seconds:
            # Under cooldown for this seat
            return None

        self.last_capture_time_by_seat[seat] = now
        dt = datetime.datetime.now()
        timestamp_str = dt.strftime("%Y-%m-%d %H:%M:%S")
        file_prefix = dt.strftime("%Y-%m-%d_%H-%M-%S")
        safe_device = device.replace(" ", "_")
        safe_seat = seat.replace(" ", "_")

        base_name = f"{file_prefix}_{safe_seat}_{safe_device}"
        image_name = f"{base_name}.jpg"
        meta_name = f"{base_name}.json"

        image_path = os.path.join(self.evidence_dir, image_name)
        meta_path = os.path.join(self.evidence_dir, meta_name)

        event_id = f"EVT-{dt.strftime('%Y%m%d-%H%M%S')}-{safe_seat}"

        metadata = {
            "event_id": event_id,
            "timestamp": timestamp_str,
            "seat": seat,
            "device": device,
            "confidence": round(float(confidence), 3),
            "box": [int(v) for v in box],
            "image_file": image_name,
            "meta_file": meta_name,
            "alert_type": "SUSPICIOUS_RECORDING_DEVICE"
        }

        try:
            # Save JPEG snapshot
            cv2.imwrite(image_path, frame, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
            # Save metadata JSON
            with open(meta_path, "w") as f:
                json.dump(metadata, f, indent=2)

            logger.info(f"Captured evidence: {image_name} for Seat {seat} ({device} @ {confidence*100:.1f}%)")
            return metadata
        except Exception as e:
            logger.error(f"Failed to save evidence {image_path}: {e}")
            return None

    def get_recent_evidence(self, limit: int = 20) -> List[Dict]:
        """Returns the most recent evidence items sorted newest first."""
        records = []
        try:
            for fname in os.listdir(self.evidence_dir):
                if fname.endswith(".json"):
                    fpath = os.path.join(self.evidence_dir, fname)
                    try:
                        with open(fpath, "r") as f:
                            data = json.load(f)
                            records.append(data)
                    except Exception:
                        continue
            # Sort descending by timestamp / event_id
            records.sort(key=lambda r: r.get("timestamp", ""), reverse=True)
            return records[:limit]
        except Exception as e:
            logger.error(f"Error reading evidence directory: {e}")
            return []
