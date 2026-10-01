"""
CinemaGuard AI — Real-Time Phone Feature Matcher & Candidate Verification Engine
Validates candidate bounding boxes against physical phone characteristics
(aspect ratio, edge contours, glass/lens specular reflection, and non-flatness)
before elevating tracks to alerts.
"""

import logging
from typing import Optional, Tuple
import cv2
import numpy as np

logger = logging.getLogger("cinemaguard.ai.matcher")


class PhoneMatcher:
    """Verifies that a visual detection candidate matches real smartphone physical traits."""

    @staticmethod
    def verify(
        bbox: Tuple[int, int, int, int],
        frame: np.ndarray,
        confidence: float,
        min_confidence: float = 0.38
    ) -> Tuple[bool, str]:
        """
        Validates whether a detected bounding box is a true smartphone or background clutter.
        Returns:
            (is_phone: bool, reason: str)
        """
        if frame is None or frame.size == 0:
            return False, "Empty frame"

        if confidence < min_confidence:
            return False, f"Confidence {confidence:.2f} below threshold {min_confidence:.2f}"

        x1, y1, x2, y2 = bbox
        w = x2 - x1
        h = y2 - y1

        if w <= 0 or h <= 0:
            return False, "Invalid box dimensions"

        # 1. Aspect Ratio Test
        # Standard smartphones (held vertically or horizontally): 1.25 to 2.85
        # Square wall switches, round lights, or horizontal furniture bars are rejected
        aspect_ratio = max(w, h) / float(min(w, h))
        if not (1.25 <= aspect_ratio <= 2.85):
            return False, f"Aspect ratio {aspect_ratio:.2f} not typical for smartphone (1.25-2.85)"

        # 2. Minimum Area Test
        area = w * h
        if area < 350:
            return False, f"Area {area}px too small for recording threat"

        # 3. Maximum Area Test (Phone cannot occupy more than 35% of the theater field of view)
        frame_h, frame_w = frame.shape[:2]
        if area > (0.35 * frame_w * frame_h):
            return False, "Area exceeds 35% of auditorium view"

        # 4. Crop & Texture Analysis
        cy1 = max(0, min(frame_h - 1, y1))
        cy2 = max(cy1 + 1, min(frame_h, y2))
        cx1 = max(0, min(frame_w - 1, x1))
        cx2 = max(cx1 + 1, min(frame_w, x2))
        crop = frame[cy1:cy2, cx1:cx2]

        if crop.size == 0:
            return False, "Empty crop"

        # 5. Flat Surface / Wall Switch Rejection
        # Wall switch plates or plain walls have low color variation
        std_lum = float(crop.std())
        if std_lum < 12.0:
            return False, f"Texture variance {std_lum:.1f} too low (flat background/wall)"

        # 6. Edge Gradient & Contour Verification
        # Real smartphones have distinct frame borders, glass reflections, or camera rings
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 50, 150)
        edge_density = float(np.count_nonzero(edges)) / float(crop.shape[0] * crop.shape[1])
        if edge_density < 0.015:
            return False, f"Edge density {edge_density:.3f} too low (lacks phone chassis boundaries)"

        return True, "Verified smartphone threat"
