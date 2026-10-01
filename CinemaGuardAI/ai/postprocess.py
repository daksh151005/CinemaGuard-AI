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
    Applies dual-stage enhancement optimized for revealing dark phone chassis,
    camera bump modules, and hand postures in dark theatre environments:
    1. Gamma correction (gamma=0.75) to elevate shadow detail without blowing highlights.
    2. CLAHE (Contrast Limited Adaptive Histogram Equalization) on L-channel in LAB space.
    """
    if frame is None or frame.size == 0:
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

    # 1. Aspect Ratio check:
    # Modern phones range from 1.30:1 to 2.40:1 (portrait or landscape).
    # Rejects squarish wall switches/sockets (1.00 - 1.20) and elongated bars (> 3.0).
    aspect_ratio = max(w, h) / float(min(w, h))
    if not (1.25 <= aspect_ratio <= 2.95):
        return False

    # 2. Minimum dimension & Area check
    if min(w, h) < 16 or max(w, h) < 28:
        return False

    area = w * h
    if area < 350:
        return False

    # 3. Maximum area check (device cannot be larger than 35% of auditorium view)
    total_area = frame_w * frame_h
    if area > (0.35 * total_area):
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
