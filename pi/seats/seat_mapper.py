"""
CinemaGuard AI — Seat Mapping Module
Maps AI detection bounding boxes to predefined cinema auditorium seats.
Uses polygon point-in-polygon testing (cv2.pointPolygonTest).
Returns 'UNKNOWN' if a detection is outside all seat boundaries. Never guesses.
"""

import json
import logging
import os
from typing import Dict, List, Optional, Tuple
import cv2
import numpy as np

logger = logging.getLogger("cinemaguard.seats")


class SeatMapper:
    """Manages cinema seating geometry and maps device detection coordinates to seats."""

    def __init__(self, config_path: Optional[str] = None):
        if config_path is None:
            config_path = os.path.join(os.path.dirname(__file__), "config.json")
        self.config_path = config_path
        self.seats: List[Dict] = []
        self.is_normalized = True
        self.load_config()

    def load_config(self) -> None:
        """Loads or reloads seat definitions from JSON config."""
        if not os.path.exists(self.config_path):
            logger.warning(f"Seat config file not found at {self.config_path}. Using empty seats.")
            self.seats = []
            return

        try:
            with open(self.config_path, "r") as f:
                data = json.load(f)
            self.is_normalized = data.get("coordinate_type", "normalized") == "normalized"
            self.seats = data.get("seats", [])
            logger.info(f"Loaded {len(self.seats)} seats from {self.config_path} (normalized={self.is_normalized})")
        except Exception as e:
            logger.error(f"Error loading seat config: {e}")
            self.seats = []

    def get_pixel_polygon(self, seat: Dict, frame_w: int, frame_h: int) -> np.ndarray:
        """Converts seat polygon vertices to pixel coordinate contours for a given frame size."""
        raw_pts = seat["polygon"]
        if self.is_normalized:
            pixel_pts = [[int(x * frame_w), int(y * frame_h)] for x, y in raw_pts]
        else:
            pixel_pts = [[int(x), int(y)] for x, y in raw_pts]
        return np.array(pixel_pts, dtype=np.int32)

    def map_box_to_seat(
        self,
        box: Tuple[int, int, int, int],
        frame_w: int,
        frame_h: int,
        use_bottom_anchor: bool = True
    ) -> str:
        """
        Maps a bounding box (x1, y1, x2, y2) to a cinema seat.
        
        Args:
            box: Bounding box tuple (x1, y1, x2, y2) in pixel coordinates.
            frame_w: Current frame width.
            frame_h: Current frame height.
            use_bottom_anchor: If True, uses the bottom-center of the box (where person's hands/lap typically are).
                              If False, uses box centroid.
                              
        Returns:
            Seat ID string (e.g. 'A3') or 'UNKNOWN'.
        """
        x1, y1, x2, y2 = box
        if use_bottom_anchor:
            anchor_x = float((x1 + x2) / 2.0)
            anchor_y = float(y2)
        else:
            anchor_x = float((x1 + x2) / 2.0)
            anchor_y = float((y1 + y2) / 2.0)

        # Test against all defined seat polygons
        for seat in self.seats:
            poly = self.get_pixel_polygon(seat, frame_w, frame_h)
            # cv2.pointPolygonTest returns > 0 (inside), 0 (on edge), < 0 (outside)
            dist = cv2.pointPolygonTest(poly, (anchor_x, anchor_y), measureDist=False)
            if dist >= 0:
                return seat["id"]

        # If bottom anchor misses, try centroid as fallback check
        if use_bottom_anchor:
            cx = float((x1 + x2) / 2.0)
            cy = float((y1 + y2) / 2.0)
            for seat in self.seats:
                poly = self.get_pixel_polygon(seat, frame_w, frame_h)
                if cv2.pointPolygonTest(poly, (cx, cy), measureDist=False) >= 0:
                    return seat["id"]

        return "UNKNOWN"

    def draw_seat_overlay(
        self,
        frame: np.ndarray,
        active_seat: Optional[str] = None,
        alpha: float = 0.25
    ) -> np.ndarray:
        """
        Draws semi-transparent seat polygons and labels on the frame.
        Active alert seat is highlighted in glowing red; clear seats in subtle cyan/green.
        """
        if not self.seats:
            return frame

        overlay = frame.copy()
        h, w = frame.shape[:2]

        for seat in self.seats:
            poly = self.get_pixel_polygon(seat, w, h)
            seat_id = seat["id"]
            is_active = (active_seat is not None and seat_id == active_seat)

            if is_active:
                fill_color = (0, 0, 220)      # Bright Red
                border_color = (0, 50, 255)
                thickness = 2
            else:
                fill_color = (120, 180, 0)    # Subtle Cyan-Green
                border_color = (160, 220, 50)
                thickness = 1

            # Fill polygon on overlay layer
            cv2.fillPoly(overlay, [poly], fill_color)
            cv2.polylines(frame, [poly], isClosed=True, color=border_color, thickness=thickness)

            # Label seat ID at polygon center
            M = cv2.moments(poly)
            if M["m00"] != 0:
                cx = int(M["m10"] / M["m00"])
                cy = int(M["m01"] / M["m00"])
            else:
                cx, cy = poly[0][0], poly[0][1]

            label = seat_id
            cv2.putText(
                frame,
                label,
                (cx - 10, cy + 4),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.35,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )

        # Blend overlay into frame
        cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0, frame)
        return frame
