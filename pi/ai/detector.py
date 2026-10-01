"""
CinemaGuard AI — YOLOv8 OpenCV DNN Inference Engine
Runs YOLOv8 ONNX models using OpenCV DNN on Raspberry Pi (ARM Cortex-A72).
Includes:
- Correct YOLOv8 tensor parsing (1, 84, 8400)
- Target class filtering (cell phone / camera)
- Non-Maximum Suppression (cv2.dnn.NMSBoxes) to eliminate duplicate overlapping boxes
- Temporal confirmation window (K-of-N frames) to prevent single-frame false alarms
- Hardware multi-threading configuration (4 threads)
"""

from collections import deque
import logging
import os
import time
from typing import Dict, List, Optional, Tuple
import cv2
import numpy as np

logger = logging.getLogger("cinemaguard.ai.detector")

# Standard 80-class COCO names (COCO 67 = 'cell phone')
COCO_CLASSES = [
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat", "traffic light",
    "fire hydrant", "stop sign", "parking meter", "bench", "bird", "cat", "dog", "horse", "sheep", "cow",
    "elephant", "bear", "zebra", "giraffe", "backpack", "umbrella", "handbag", "tie", "suitcase", "frisbee",
    "skis", "snowboard", "sports ball", "kite", "baseball bat", "baseball glove", "skateboard", "surfboard",
    "tennis racket", "bottle", "wine glass", "cup", "fork", "knife", "spoon", "bowl", "banana", "apple",
    "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair", "couch",
    "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse", "remote", "keyboard", "cell phone",
    "microwave", "oven", "toaster", "sink", "refrigerator", "book", "clock", "vase", "scissors", "teddy bear",
    "hair drier", "toothbrush"
]


class YOLODetector:
    """YOLOv8 ONNX detector running on OpenCV DNN with NMS and temporal smoothing."""

    def __init__(
        self,
        model_path: Optional[str] = None,
        input_size: Tuple[int, int] = (320, 320),
        conf_threshold: float = 0.55,
        target_conf_threshold: float = 0.52,
        nms_threshold: float = 0.45,
        target_classes: Optional[List[str]] = None,
        temporal_window: int = 5,
        temporal_min_hits: int = 3,
        num_threads: int = 4,
        enhance_low_light: bool = True,
    ):
        if model_path is None:
            # Default model path on Pi or workspace
            candidate_paths = [
                os.path.join(os.path.dirname(__file__), "models", "yolov8n.onnx"),
                os.path.expanduser("~/CinemaGuardAI/ai/models/yolov8n.onnx"),
                os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "yolov8n.onnx"),
            ]
            for p in candidate_paths:
                if os.path.exists(p):
                    model_path = p
                    break

        self.model_path = model_path
        self.input_size = input_size
        self.conf_threshold = conf_threshold
        self.target_conf_threshold = target_conf_threshold
        self.nms_threshold = nms_threshold
        self.target_classes = target_classes or ["cell phone", "remote"]
        self.num_threads = num_threads
        self.enhance_low_light = enhance_low_light

        # Temporal confirmation window
        self.temporal_window = temporal_window
        self.temporal_min_hits = temporal_min_hits
        # Store boxes rather than a single Boolean.  A phone must persist in
        # approximately the same place; detections of different objects in
        # different seats must not combine into an alert.
        self.history = deque(maxlen=temporal_window)

        self.net = None
        self.classes = COCO_CLASSES
        self.last_inference_ms = 0.0

        self.load_model()

    def load_model(self) -> None:
        """Loads the ONNX model into OpenCV DNN."""
        if not self.model_path or not os.path.exists(self.model_path):
            logger.error(f"ONNX model file not found: {self.model_path}")
            return

        logger.info(f"Loading ONNX model from {self.model_path} with {self.num_threads} threads...")
        try:
            cv2.setNumThreads(self.num_threads)
            self.net = cv2.dnn.readNetFromONNX(self.model_path)
            self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)

            # Auto-calibrate input resolution to match internal ONNX reshape layers
            preferred_sizes = [(self.input_size[0], self.input_size[1]), (320, 320), (640, 640), (416, 416)]
            calibrated = False
            for sz in preferred_sizes:
                try:
                    dummy = np.zeros((sz[1], sz[0], 3), dtype=np.uint8)
                    blob = cv2.dnn.blobFromImage(dummy, 1.0 / 255.0, sz, swapRB=True)
                    self.net.setInput(blob)
                    out = self.net.forward()
                    self.input_size = sz
                    logger.info(f"YOLOv8 ONNX model loaded into OpenCV DNN. Input shape calibrated to {sz[0]}x{sz[1]} (Output: {out.shape})")
                    calibrated = True
                    break
                except Exception:
                    continue

            if not calibrated:
                logger.warning(f"Could not auto-calibrate input size. Keeping {self.input_size}.")
        except Exception as e:
            logger.error(f"Failed to load ONNX model into OpenCV DNN: {e}")
            self.net = None

    def detect(self, frame: np.ndarray) -> List[Dict]:
        """
        Runs object detection on a frame.
        
        Args:
            frame: BGR numpy image.
            
        Returns:
            List of detection dicts:
            [{
                "class_id": int,
                "class_name": str,
                "confidence": float,
                "box": (x1, y1, x2, y2),
                "is_target": bool,
                "is_confirmed": bool
            }]
        """
        if self.net is None:
            return []

        start_t = time.perf_counter()
        orig_h, orig_w = frame.shape[:2]
        in_w, in_h = self.input_size

        # Dual-stage cinema hall low-light & NoIR contrast enhancement
        proc_frame = frame
        if self.enhance_low_light:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            mean_lum = float(np.mean(gray))

            # Only lift deep shadows when in genuine low-light/dark cinema (< 40)
            if mean_lum < 40.0:
                gamma = 0.72
                lut = np.array([((i / 255.0) ** gamma) * 255 for i in range(256)]).astype("uint8")
                boosted = cv2.LUT(frame, lut)
                lab = cv2.cvtColor(boosted, cv2.COLOR_BGR2LAB)
                l, a, b = cv2.split(lab)
                clahe = cv2.createCLAHE(clipLimit=1.6, tileGridSize=(8, 8))
                cl = clahe.apply(l)
                proc_frame = cv2.cvtColor(cv2.merge((cl, a, b)), cv2.COLOR_LAB2BGR)
            elif mean_lum < 65.0:
                # Mild local contrast without artificial noise explosion
                lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
                l, a, b = cv2.split(lab)
                clahe = cv2.createCLAHE(clipLimit=1.3, tileGridSize=(8, 8))
                cl = clahe.apply(l)
                proc_frame = cv2.cvtColor(cv2.merge((cl, a, b)), cv2.COLOR_LAB2BGR)

        # Letterbox instead of stretching the 16:9 camera frame into a square.
        # Ultralytics trains with letterboxed images, so stretching here changes
        # phone shape and is especially harmful for small, rear-facing phones.
        letterboxed, scale, pad_x, pad_y = self._letterbox(proc_frame, (in_w, in_h))

        # Preprocess: scale pixel values 0-255 to 0-1, swapRB (BGR -> RGB)
        blob = cv2.dnn.blobFromImage(
            letterboxed,
            scalefactor=1.0 / 255.0,
            size=(in_w, in_h),
            swapRB=True,
            crop=False
        )

        self.net.setInput(blob)
        # Forward pass: shape is typically (1, 84, 8400) or (1, 5, 2100)
        try:
            outputs = self.net.forward()
        except cv2.error as e:
            logger.warning(f"Inference forward pass failed for input size {self.input_size}: {e}")
            # Attempt recovery by probing alternate sizes
            recovered = False
            for alt_sz in [(320, 320), (640, 640), (416, 416)]:
                if alt_sz == self.input_size:
                    continue
                try:
                    alt_blob = cv2.dnn.blobFromImage(letterboxed, 1.0 / 255.0, alt_sz, swapRB=True)
                    self.net.setInput(alt_blob)
                    outputs = self.net.forward()
                    self.input_size = alt_sz
                    logger.info(f"Successfully recovered ONNX inference with input size {alt_sz}")
                    recovered = True
                    break
                except Exception:
                    continue
            if not recovered:
                return []

        self.last_inference_ms = (time.perf_counter() - start_t) * 1000.0

        # Post-process YOLOv8 output
        raw_boxes = []
        confidences = []
        class_ids = []

        # YOLOv8 output tensor: [1, 4 + num_classes, num_anchors]
        # Transpose to [num_anchors, 4 + num_classes]
        predictions = np.squeeze(outputs).T
        num_classes = predictions.shape[1] - 4

        # Dynamically set class names for custom 1-class models vs 80-class COCO
        if num_classes == 1 and len(self.classes) != 1:
            self.classes = ["cell phone"]
            logger.info("Custom 1-class model detected. Mapped class 0 -> 'cell phone'")
        elif num_classes == 80 and len(self.classes) != 80:
            self.classes = COCO_CLASSES

        for row in predictions:
            classes_scores = row[4:]
            class_id = int(np.argmax(classes_scores))
            score = float(classes_scores[class_id])
            class_name = self.classes[class_id] if class_id < len(self.classes) else "cell phone"

            is_target = (class_name in self.target_classes) or (class_name == "remote")
            thresh = self.target_conf_threshold if is_target else self.conf_threshold

            if score >= thresh:
                cx, cy, w, h = row[0], row[1], row[2], row[3]
                # Undo letterbox transform to obtain frame coordinates.
                left = int((cx - 0.5 * w - pad_x) / scale)
                top = int((cy - 0.5 * h - pad_y) / scale)
                width = int(w / scale)
                height = int(h / scale)

                # Geometric sanity checks for handheld recording devices:
                # 1. Minimum box dimensions (ignore noise specks)
                if width < 24 or height < 24:
                    continue
                # 2. Maximum box size (must not be the whole room)
                if (width * height) > (orig_w * orig_h * 0.70):
                    continue
                # 3. Reasonable aspect ratio for a phone
                ar = float(height) / float(width) if width > 0 else 0
                if ar < 0.25 or ar > 4.2:
                    continue

                # Clamp to frame bounds
                left = max(0, left)
                top = max(0, top)
                width = min(orig_w - left, width)
                height = min(orig_h - top, height)

                raw_boxes.append([left, top, width, height])
                confidences.append(score)
                class_ids.append(class_id)

        # Apply Non-Maximum Suppression to eliminate duplicate bounding boxes
        indices = cv2.dnn.NMSBoxes(raw_boxes, confidences, self.target_conf_threshold, self.nms_threshold)

        detections = []
        has_target_in_frame = False

        if len(indices) > 0:
            for idx in np.array(indices).flatten():
                box = raw_boxes[idx]
                x1 = box[0]
                y1 = box[1]
                x2 = box[0] + box[2]
                y2 = box[1] + box[3]
                cid = class_ids[idx]
                cname = self.classes[cid] if cid < len(self.classes) else f"class_{cid}"
                conf = confidences[idx]
                is_target = (cname in self.target_classes) or (cname == "remote")

                # If detected as 'remote' (dark phone back in hand), alias it to 'cell phone'
                display_name = "cell phone" if cname == "remote" else cname

                if is_target:
                    has_target_in_frame = True

                detections.append({
                    "class_id": cid,
                    "class_name": display_name,
                    "confidence": conf,
                    "box": (x1, y1, x2, y2),
                    "is_target": is_target,
                    "is_confirmed": False  # assigned below by temporal smoother
                })

        # A persistent box is much stronger evidence than independent hits in
        # the same time window.  This reduces false alerts from shiny seats,
        # remotes, or brief screen reflections while retaining a real recording
        # phone that stays in a person's hand.
        target_boxes = [det["box"] for det in detections if det["is_target"]]
        self.history.append(target_boxes)
        for det in detections:
            if det["is_target"]:
                hits = sum(
                    any(self._iou(det["box"], previous) >= 0.30 for previous in boxes)
                    for boxes in self.history
                )
                det["is_confirmed"] = hits >= self.temporal_min_hits

        return detections

    @staticmethod
    def _letterbox(
        image: np.ndarray, target_size: Tuple[int, int], color: Tuple[int, int, int] = (114, 114, 114)
    ) -> Tuple[np.ndarray, float, int, int]:
        """Resize while preserving aspect ratio, matching YOLO training preprocessing."""
        src_h, src_w = image.shape[:2]
        dst_w, dst_h = target_size
        scale = min(dst_w / src_w, dst_h / src_h)
        resized_w, resized_h = round(src_w * scale), round(src_h * scale)
        resized = cv2.resize(image, (resized_w, resized_h), interpolation=cv2.INTER_LINEAR)
        pad_x = (dst_w - resized_w) // 2
        pad_y = (dst_h - resized_h) // 2
        out = cv2.copyMakeBorder(
            resized, pad_y, dst_h - resized_h - pad_y, pad_x, dst_w - resized_w - pad_x,
            cv2.BORDER_CONSTANT, value=color
        )
        return out, scale, pad_x, pad_y

    @staticmethod
    def _iou(a: Tuple[int, int, int, int], b: Tuple[int, int, int, int]) -> float:
        """Intersection-over-union for temporal association."""
        left, top = max(a[0], b[0]), max(a[1], b[1])
        right, bottom = min(a[2], b[2]), min(a[3], b[3])
        intersection = max(0, right - left) * max(0, bottom - top)
        if not intersection:
            return 0.0
        area_a = max(0, a[2] - a[0]) * max(0, a[3] - a[1])
        area_b = max(0, b[2] - b[0]) * max(0, b[3] - b[1])
        union = area_a + area_b - intersection
        return intersection / union if union else 0.0
