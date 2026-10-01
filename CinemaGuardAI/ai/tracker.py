"""
CinemaGuard AI — Lightweight Object Tracker & Temporal Confirmation Engine
Prevents single-frame false alarms and alert spamming by tracking candidate recording
devices over time and space before confirming an alert.
"""

from collections import deque
import logging
import time
from typing import Dict, List, Optional, Tuple

from .detector import Detection
from .postprocess import compute_iou
try:
    from ..config.loader import get_config
except (ImportError, ValueError):
    try:
        from config.loader import get_config
    except ImportError:
        from CinemaGuardAI.config.loader import get_config


logger = logging.getLogger("cinemaguard.ai.tracker")


THREAT_FAMILIES = {"camera", "cell_phone", "cell phone", "phone", "remote", "recording_device"}


def is_compatible_threat(cls1: str, cls2: str) -> bool:
    if cls1 == cls2:
        return True
    c1 = cls1.lower().replace("_", " ")
    c2 = cls2.lower().replace("_", " ")
    if c1 in THREAT_FAMILIES and c2 in THREAT_FAMILIES:
        return True
    return c1.split()[0] == c2.split()[0]


class TrackedObject:
    """Represents a continuous detection track across frames."""

    def __init__(self, track_id: int, initial_detection: Detection):
        self.track_id = track_id
        self.class_name = initial_detection.class_name
        self.current_bbox = initial_detection.bbox
        self.current_confidence = initial_detection.confidence

        self.first_seen = initial_detection.timestamp
        self.last_seen = initial_detection.timestamp
        self.frames_confirmed = 1
        self.history = deque(maxlen=30)
        self.history.append((initial_detection.timestamp, initial_detection.bbox, initial_detection.confidence))

        # Alert status
        self.alert_triggered = False
        self.event_id: Optional[str] = None
        self.assigned_seat: str = "UNKNOWN"
        self.ir_corroborated: bool = False
        self.dwell_time: float = 0.0

    def update(self, detection: Detection) -> None:
        self.current_bbox = detection.bbox
        self.current_confidence = detection.confidence
        self.last_seen = detection.timestamp
        self.frames_confirmed += 1
        if detection.class_name == "camera":
            self.class_name = "camera"
        self.history.append((detection.timestamp, detection.bbox, detection.confidence))

    @property
    def average_confidence(self) -> float:
        if not self.history:
            base = self.current_confidence
        else:
            base = float(sum(item[2] for item in self.history) / len(self.history))
        if self.ir_corroborated:
            return min(0.99, round(base * 1.15, 3))
        return base


class TemporalTracker:
    """
    Lightweight tracker associating detections across consecutive frames via IoU and distance.
    Enforces temporal confirmation (e.g., K-of-N hits within time window) before elevating to alert.
    """

    def __init__(self):
        cfg = get_config()
        self.cfg = cfg
        self.min_confirmations = cfg.get("ai.confirmation_frames", 3)
        self.confirmation_window = cfg.get("ai.confirmation_window_seconds", 3.0)
        self.iou_threshold = cfg.get("ai.spatial_iou_threshold", 0.20)
        self.max_lost_time = 2.5  # seconds before dropped track is discarded

        self._next_track_id = 1
        self.active_tracks: Dict[int, TrackedObject] = {}

    def update(
        self,
        detections: List[Detection],
        current_time: float,
        ir_active: bool = False,
        seat_mapper = None,
        frame_w: int = 640,
        frame_h: int = 360,
        ir_seat: str = "B2"
    ) -> Tuple[List[Detection], List[TrackedObject]]:
        """
        Updates tracks with new detections.
        Returns:
            (annotated_detections_with_track_ids, confirmed_alert_candidates)
        """
        matched_detections = set()
        matched_tracks = set()

        # 1. Match new detections with existing tracks using IoU and Center Distance
        for track_id, track in self.active_tracks.items():
            best_score = -1.0
            best_det_idx = -1

            tc_x = (track.current_bbox[0] + track.current_bbox[2]) / 2.0
            tc_y = (track.current_bbox[1] + track.current_bbox[3]) / 2.0

            for idx, det in enumerate(detections):
                if idx in matched_detections:
                    continue
                # Compatible recording device threat check
                if not is_compatible_threat(det.class_name, track.class_name):
                    continue

                iou = compute_iou(track.current_bbox, det.bbox)

                dc_x = (det.bbox[0] + det.bbox[2]) / 2.0
                dc_y = (det.bbox[1] + det.bbox[3]) / 2.0
                dist = ((tc_x - dc_x) ** 2 + (tc_y - dc_y) ** 2) ** 0.5

                # Match if IoU >= threshold OR centers are within 90px
                if iou >= self.iou_threshold or dist <= 90.0:
                    score = iou + max(0.0, 1.0 - (dist / 120.0))
                    if score > best_score:
                        best_score = score
                        best_det_idx = idx

            if best_det_idx >= 0:
                det = detections[best_det_idx]
                det.track_id = track_id
                track.update(det)
                matched_detections.add(best_det_idx)
                matched_tracks.add(track_id)

        # 2. Spawn new tracks for unmatched detections
        for idx, det in enumerate(detections):
            if idx not in matched_detections:
                new_id = self._next_track_id
                self._next_track_id += 1
                det.track_id = new_id
                new_track = TrackedObject(new_id, det)
                self.active_tracks[new_id] = new_track

        # 3. Clean up expired tracks
        expired = []
        for track_id, track in self.active_tracks.items():
            if current_time - track.last_seen > self.max_lost_time:
                expired.append(track_id)
        for tid in expired:
            del self.active_tracks[tid]

        # 4. Check for temporal confirmation with seat-specific IR sensor acceleration
        confirmed_candidates: List[TrackedObject] = []
        dwell_required = float(self.cfg.get("ai.dwell_required_seconds", 5.0))
        fast_dwell = float(self.cfg.get("esp32.ir_sensor.fast_dwell_seconds", 3.5))

        for track in self.active_tracks.values():
            # If seat_mapper provided, localize track to its seat
            if seat_mapper is not None:
                track.assigned_seat = seat_mapper.map_box_to_seat(
                    track.current_bbox, frame_w, frame_h,
                    min_confidence=0.15,
                    actual_confidence=track.average_confidence
                )

            # Strictly require track to match the physical IR sensor seat (e.g. B2)
            if ir_active and track.assigned_seat == ir_seat:
                track.ir_corroborated = True
            else:
                track.ir_corroborated = False

            # Use fast dwell only if dual-sensor confirmed at this seat
            target_dwell = fast_dwell if track.ir_corroborated else dwell_required

            if not track.alert_triggered:
                dwell = max(0.0, current_time - track.first_seen)
                track.dwell_time = min(target_dwell, round(dwell, 1))

                # Check hits within the temporal window
                recent_hits = [
                    h for h in track.history
                    if (current_time - h[0]) <= self.confirmation_window
                ]
                # Require both temporal hit consistency AND >= target dwell time
                if len(recent_hits) >= self.min_confirmations and dwell >= target_dwell:
                    confirmed_candidates.append(track)
            else:
                track.dwell_time = target_dwell  # Stop timer in frame once confirmed!

        return detections, confirmed_candidates
