"""
CinemaGuard AI — Asynchronous Evidence Capture Manager
Captures raw frame, annotated frame, and metadata JSON in dedicated event folders.
Executes non-blocking file I/O to guarantee zero camera or AI inference stutter.
"""

from concurrent.futures import ThreadPoolExecutor
import datetime
import json
import logging
import os
import time
from typing import Dict, List, Optional, Tuple
import cv2
import numpy as np

try:
    from ..config.loader import get_config
except (ImportError, ValueError):
    try:
        from config.loader import get_config
    except ImportError:
        from CinemaGuardAI.config.loader import get_config

logger = logging.getLogger("cinemaguard.events")


class EvidenceManager:
    """Manages secure, non-blocking evidence recording and retrieval."""

    def __init__(self, evidence_dir: Optional[str] = None):
        cfg = get_config()
        self.cfg = cfg
        if evidence_dir is None:
            ev_rel = cfg.get("evidence.directory", "evidence")
            evidence_dir = cfg.resolve_path(ev_rel)

        self.evidence_dir = os.path.abspath(evidence_dir)
        self.cooldown_seconds = cfg.get("evidence.cooldown_seconds", 5.0)
        self.jpeg_quality = cfg.get("evidence.jpeg_quality", 92)

        os.makedirs(self.evidence_dir, exist_ok=True)
        # Thread pool to ensure disk writes never block real-time camera/AI
        self._writer_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="EvidenceIO")
        self._seat_cooldowns: Dict[str, float] = {}

    def is_in_cooldown(self, seat: str) -> bool:
        """Checks if a seat is currently under alert cooldown."""
        last_t = self._seat_cooldowns.get(seat, 0.0)
        return (time.time() - last_t) < self.cooldown_seconds

    def record_alert_evidence(
        self,
        event_id: str,
        raw_frame: np.ndarray,
        annotated_frame: np.ndarray,
        seat: str,
        device: str,
        confidence: float,
        bbox: Tuple[int, int, int, int],
        model_name: str,
        model_version: str,
        is_test: bool = False
    ) -> Optional[Dict]:
        """
        Saves original.jpg, annotated.jpg, and metadata.json in evidence/YYYY/MM/<event_id>/.
        Asynchronously dispatched.
        """
        now = time.time()
        self._seat_cooldowns[seat] = now

        dt = datetime.datetime.now()
        year_str = dt.strftime("%Y")
        month_str = dt.strftime("%m")
        timestamp_str = dt.strftime("%Y-%m-%d %H:%M:%S")

        event_folder = os.path.join(self.evidence_dir, year_str, month_str, event_id)
        os.makedirs(event_folder, exist_ok=True)

        meta = {
            "event_id": event_id,
            "timestamp": timestamp_str,
            "seat": seat,
            "device": device,
            "confidence": round(float(confidence), 3),
            "bbox": list(bbox),
            "model": model_name,
            "model_version": model_version,
            "test": is_test,
            "evidence_path": os.path.relpath(event_folder, os.path.dirname(self.evidence_dir))
        }

        # Dispatch async disk write
        raw_copy = raw_frame.copy() if raw_frame is not None else None
        annot_copy = annotated_frame.copy() if annotated_frame is not None else None
        self._writer_pool.submit(self._write_files_worker, event_folder, raw_copy, annot_copy, meta)

        logger.info(f"Dispatched async evidence capture for event {event_id} (Seat: {seat}, Device: {device})")
        return meta

    def _write_files_worker(self, folder: str, raw_frame: Optional[np.ndarray], annot_frame: Optional[np.ndarray], meta: Dict) -> None:
        """Background thread executing compression and disk writing."""
        try:
            # 1. Save original frame
            if raw_frame is not None:
                orig_path = os.path.join(folder, "original.jpg")
                cv2.imwrite(orig_path, raw_frame, [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_quality])

            # 2. Save annotated frame
            if annot_frame is not None:
                annot_path = os.path.join(folder, "annotated.jpg")
                cv2.imwrite(annot_path, annot_frame, [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_quality])

            # 3. Save metadata JSON
            meta_path = os.path.join(folder, "metadata.json")
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f, indent=2)

            logger.info(f"Evidence files successfully written to {folder}")
        except Exception as e:
            logger.error(f"Failed to write evidence files in {folder}: {e}")

    def get_recent_evidence(self, limit: int = 20) -> List[Dict]:
        """Scans evidence directory for recent events and returns list of metadata."""
        records = []
        if not os.path.exists(self.evidence_dir):
            return records

        for root, dirs, files in os.walk(self.evidence_dir):
            if "metadata.json" in files:
                meta_file = os.path.join(root, "metadata.json")
                try:
                    with open(meta_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        records.append(data)
                except Exception:
                    pass

        # Sort newest first by timestamp
        records.sort(key=lambda r: r.get("timestamp", ""), reverse=True)
        return records[:limit]

    def shutdown(self) -> None:
        self._writer_pool.shutdown(wait=True)
