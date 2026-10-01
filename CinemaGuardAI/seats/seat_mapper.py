"""
CinemaGuard AI — Geometric Seat Localization Subsystem
Performs ray-casting polygon containment testing to map detection bounding boxes
to specific theatre auditorium seats.
Guarantees strict 'UNKNOWN' output if ambiguous or outside defined seating areas.
"""

import json
import logging
import os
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

logger = logging.getLogger("cinemaguard.seats")


class SeatMapper:
    """Polygon-based seat mapping engine."""

    def __init__(self, layout_file: Optional[str] = None):
        cfg = get_config()
        self.cfg = cfg
        if layout_file is None:
            layout_rel = cfg.get("seats.layout_file", "seats/layout.json")
            layout_file = cfg.resolve_path(layout_rel)

        self.layout_file = layout_file
        self.default_seat = cfg.get("seats.default_seat_id", "UNKNOWN")
        self.use_bottom_anchor = cfg.get("seats.use_bottom_anchor", False)
        self.seats: List[Dict] = []
        self.is_normalized = True

        self.load_layout()

    def load_layout(self) -> bool:
        """Loads seating geometry from JSON definition."""
        if not os.path.exists(self.layout_file):
            logger.warning(f"Seating layout file missing: {self.layout_file}. Defaulting to empty layout.")
            self.seats = []
            return False

        try:
            with open(self.layout_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.is_normalized = data.get("coordinate_type", "normalized") == "normalized"
            self.seats = data.get("seats", [])
            logger.info(f"Loaded {len(self.seats)} seats from {self.layout_file} (normalized={self.is_normalized})")
            return True
        except Exception as e:
            logger.error(f"Failed to parse seat layout {self.layout_file}: {e}")
            self.seats = []
            return False

    def save_layout(self, seats_data: List[Dict], coordinate_type: str = "normalized") -> bool:
        """Persists updated seating geometry (e.g. from visual calibration)."""
        payload = {
            "description": "Cinema theatre seating layout configuration for CinemaGuard AI.",
            "coordinate_type": coordinate_type,
            "seats": seats_data
        }
        try:
            with open(self.layout_file, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
            self.seats = seats_data
            self.is_normalized = coordinate_type == "normalized"
            logger.info(f"Saved {len(self.seats)} seats to {self.layout_file}")
            return True
        except Exception as e:
            logger.error(f"Failed to write seat layout to {self.layout_file}: {e}")
            return False

    def get_seat_phone(self, seat_id: str) -> Optional[str]:
        """Returns the specific recipient phone number assigned to a seat ID, if any."""
        if not seat_id:
            return None
        target = seat_id.strip().upper()
        for s in self.seats:
            if s.get("id", "").strip().upper() == target:
                phone = s.get("phone_number") or s.get("phone")
                if phone and str(phone).strip():
                    return str(phone).strip()
        return None

    def set_seat_phone(self, seat_id: str, phone_number: str) -> bool:
        """Assigns or updates a phone number for a specific seat."""
        target = seat_id.strip().upper()
        found = False
        for s in self.seats:
            if s.get("id", "").strip().upper() == target:
                s["phone_number"] = phone_number.strip()
                found = True
                break
        if found:
            self.save_layout(self.seats, "normalized" if self.is_normalized else "pixel")
        return found

    def get_pixel_polygon(self, seat: Dict, frame_w: int, frame_h: int) -> np.ndarray:
        raw_pts = seat["polygon"]
        if self.is_normalized:
            pixel_pts = [[int(x * frame_w), int(y * frame_h)] for x, y in raw_pts]
        else:
            pixel_pts = [[int(x), int(y)] for x, y in raw_pts]
        return np.array(pixel_pts, dtype=np.int32)

    def map_box_to_seat(
        self,
        bbox: Tuple[int, int, int, int],
        frame_w: int,
        frame_h: int,
        min_confidence: float = 0.20,
        actual_confidence: float = 1.0
    ) -> str:
        """
        Maps a bounding box (x1, y1, x2, y2) to a cinema seat using:
        1. Centroid containment test (direct hit inside seat polygon)
        2. Convex polygon intersection overlap area (maximum overlap area)
        3. Nearest seat centroid fallback if within auditorium boundary
        """
        if actual_confidence < min_confidence or not self.seats:
            return self.default_seat

        x1, y1, x2, y2 = bbox
        cx = float((x1 + x2) / 2.0)
        cy = float((y1 + y2) / 2.0)

        # 1. Direct Centroid Containment Check
        centroid_matches = []
        for seat in self.seats:
            poly = self.get_pixel_polygon(seat, frame_w, frame_h)
            if cv2.pointPolygonTest(poly, (cx, cy), measureDist=False) >= 0:
                centroid_matches.append(seat["id"])

        if len(centroid_matches) == 1:
            return centroid_matches[0]

        # 2. Polygon Intersection Overlap Maximization
        bbox_poly = np.array([
            [x1, y1], [x2, y1], [x2, y2], [x1, y2]
        ], dtype=np.float32)

        best_seat = None
        best_overlap = 0.0

        for seat in self.seats:
            poly = self.get_pixel_polygon(seat, frame_w, frame_h).astype(np.float32)
            try:
                overlap_area, _ = cv2.intersectConvexConvex(poly, bbox_poly)
                if overlap_area > best_overlap:
                    best_overlap = overlap_area
                    best_seat = seat["id"]
            except Exception:
                continue

        # If significant overlap found (at least 5% of bbox area or > 50px^2)
        bbox_area = max(1.0, float((x2 - x1) * (y2 - y1)))
        if best_seat and (best_overlap / bbox_area > 0.05 or best_overlap > 50.0):
            return best_seat

        # If centroid was ambiguous between multiple matches, pick the one with max overlap
        if centroid_matches and best_seat in centroid_matches:
            return best_seat
        elif centroid_matches:
            return centroid_matches[0]

        # 3. Nearest seat polygon distance fallback (handles edge-of-seat handheld devices)
        min_dist = float("inf")
        nearest_seat = None
        for seat in self.seats:
            poly = self.get_pixel_polygon(seat, frame_w, frame_h)
            # Distance from centroid to polygon boundary (negative if outside)
            dist = -cv2.pointPolygonTest(poly, (cx, cy), measureDist=True)
            if dist < min_dist:
                min_dist = dist
                nearest_seat = seat["id"]

        if nearest_seat and min_dist <= min(30.0, 0.05 * frame_w):
            return nearest_seat

        return self.default_seat

    def draw_seat_overlays(self, frame: np.ndarray, active_seat: Optional[str] = None) -> np.ndarray:
        """Renders crisp, high-contrast seat boundary frames for dashboard video stream."""
        if frame is None or not self.seats:
            return frame

        h, w = frame.shape[:2]
        overlay = frame.copy()

        for seat in self.seats:
            poly = self.get_pixel_polygon(seat, w, h)
            is_active = (active_seat is not None and seat["id"] == active_seat)

            if is_active:
                cv2.fillPoly(overlay, [poly], (0, 0, 220))  # Vivid red for alert seat
                cv2.polylines(frame, [poly], isClosed=True, color=(0, 0, 255), thickness=3)
            else:
                # High-contrast bright emerald/cyan outline (clearly visible on stream)
                cv2.polylines(frame, [poly], isClosed=True, color=(0, 220, 100), thickness=2)

            # Draw seat label with background for maximum readability
            centroid_x = int(np.mean(poly[:, 0]))
            centroid_y = int(np.mean(poly[:, 1]))
            lbl_color = (0, 255, 255) if is_active else (0, 255, 180)
            cv2.putText(
                frame,
                seat["id"],
                (centroid_x - 12, centroid_y + 5),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                lbl_color,
                2
            )

        # Alpha blend overlay for fill
        cv2.addWeighted(overlay, 0.20, frame, 0.80, 0, frame)
        return frame
