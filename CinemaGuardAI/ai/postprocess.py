"""
CinemaGuard AI — Preprocessing and Postprocessing Utilities
Includes letterbox scaling, back-of-phone low-light enhancement,
geometric validation, and NMS/IoU helpers.
"""

from typing import List, Optional, Tuple
import cv2
import numpy as np


def enhance_low_light(frame: np.ndarray, clip_limit: float = 2.2, tile_grid_size: Tuple[int, int] = (8, 8)) -> np.ndarray:
    """
    Applies adaptive dual-stage enhancement optimized for dark cinema theater environments:
    - If ambient light is normal (mean luminance > 55), returns the unaltered frame to preserve
      natural contrast and prevent color distortion on NoIR sensors.
    - If dark (mean luminance <= 55), applies gamma correction + CLAHE on L-channel.
    """
    if frame is None or frame.size == 0:
        return frame

    # Auto-adaptive: do not distort well-lit frames (e.g. testing in lit room)
    mean_lum = float(np.mean(frame))
    if mean_lum > 55.0:
        return frame

    # Stage 1: Gamma correction for dark tones
    inv_gamma = 0.75
    lut = np.array([((i / 255.0) ** inv_gamma) * 255 for i in range(256)]).astype("uint8")
    gamma_frame = cv2.LUT(frame, lut)

    # Stage 2: CLAHE on L channel
    lab = cv2.cvtColor(gamma_frame, cv2.COLOR_BGR2LAB)
    l_channel, a_channel, b_channel = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=tile_grid_size)
    l_enhanced = clahe.apply(l_channel)
    lab_merged = cv2.merge([l_enhanced, a_channel, b_channel])
    return cv2.cvtColor(lab_merged, cv2.COLOR_LAB2BGR)


def letterbox(
    img: np.ndarray,
    target_size: Tuple[int, int] = (320, 320),
    fill_color: Tuple[int, int, int] = (114, 114, 114)
) -> Tuple[np.ndarray, float, int, int]:
    """
    Resizes an image with aspect-ratio preservation and center grey padding.
    Prevents non-uniform squashing/stretching of rectangular phone geometry.
    Returns:
        (padded_image, scale_factor, pad_x, pad_y)
    """
    h, w = img.shape[:2]
    th, tw = target_size
    scale = min(tw / float(w), th / float(h))
    nw, nh = int(round(w * scale)), int(round(h * scale))

    resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
    canvas = np.full((th, tw, 3), fill_color, dtype=np.uint8)

    pad_x = (tw - nw) // 2
    pad_y = (th - nh) // 2
    canvas[pad_y:pad_y + nh, pad_x:pad_x + nw] = resized

    return canvas, scale, pad_x, pad_y


def validate_phone_geometry(
    bbox: Tuple[int, int, int, int],
    frame_w: int,
    frame_h: int,
    raw_frame: Optional[np.ndarray] = None
) -> bool:
    """
    Validates physical characteristics for both mobile phones and cameras
    (DSLRs, compact digital cameras, camcorders, action cameras).
    Rejects architecture, chairs, large walls, and bright spotlights.
    """
    x1, y1, x2, y2 = bbox
    w = x2 - x1
    h = y2 - y1

    if w <= 0 or h <= 0:
        return False

    # Ceiling light fixture rejection (only if extremely high up and blown out white)
    if y1 < int(frame_h * 0.04) and raw_frame is not None:
        crop_top = raw_frame[max(0, y1):min(frame_h, y2), max(0, x1):min(frame_w, x2)]
        if crop_top.size > 0 and float(crop_top.mean()) > 235:
            return False

    # 1. Aspect Ratio check:
    # Smartphones in recording posture range from 1.02 to 3.20 (accounting for hand grip)
    aspect_ratio = max(w, h) / float(min(w, h))
    if not (1.02 <= aspect_ratio <= 3.20):
        return False

    # 2. Minimum dimension & Area check
    area = w * h
    if min(w, h) < 10 or area < 100:
        return False

    # 3. Maximum dimension check (Wall / Giant Furniture Rejection)
    # Allows both close-up (laptop/desk) and distant (auditorium row) phones
    max_w = int(frame_w * 0.55)
    max_h = int(frame_h * 0.70)
    max_area = int(frame_w * frame_h * 0.35)
    if w > max_w or h > max_h or area > max_area:
        return False

    # 4. Glare, Flatness, & Wall-plate Rejection
    if raw_frame is not None and raw_frame.size > 0:
        cy1 = max(0, min(frame_h - 1, y1))
        cy2 = max(cy1 + 1, min(frame_h, y2))
        cx1 = max(0, min(frame_w - 1, x1))
        cx2 = max(cx1 + 1, min(frame_w, x2))
        crop = raw_frame[cy1:cy2, cx1:cx2]
        if crop.size > 0:
            mean_lum = float(crop.mean())
            std_lum = float(crop.std())
            # Blown out spotlight or lamp: extreme brightness with zero texture
            if mean_lum > 230 and std_lum < 16:
                return False
            # Flat wall / plain plate check: real phone chassis & screen has edge contrast (std > 12)
            if std_lum < 12:
                return False

    return True


def compute_iou(boxA: Tuple[int, int, int, int], boxB: Tuple[int, int, int, int]) -> float:
    """Computes Intersection over Union between two bounding boxes [x1, y1, x2, y2]."""
    xA = max(boxA[0], boxB[0])
    yA = max(boxA[1], boxB[1])
    xB = min(boxA[2], boxB[2])
    yB = min(boxA[3], boxB[3])

    interArea = max(0, xB - xA) * max(0, yB - yA)
    boxAArea = max(1, (boxA[2] - boxA[0]) * (boxA[3] - boxA[1]))
    boxBArea = max(1, (boxB[2] - boxB[0]) * (boxB[3] - boxB[1]))

    return float(interArea) / float(boxAArea + boxBArea - interArea)
