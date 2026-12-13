"""
CinemaGuard AI — YOLOv8 ONNX OpenCV DNN Detector
Optimized for Raspberry Pi 4 (Quad-core Cortex-A72) CPU execution.
Features aspect-ratio-preserving letterboxing, multi-phone simultaneous tracking,
specialized phone-back multi-lens detection, and strict non-phone rejection filtering.
"""

import json
import logging
import os
import time
from typing import Dict, List, Optional, Tuple
import cv2
import numpy as np

from .detector import BaseDetector, Detection
from .phone_matcher import PhoneMatcher
from .postprocess import enhance_low_light, letterbox, validate_phone_geometry
try:
    from ..config.loader import get_config
except (ImportError, ValueError):
    try:
        from config.loader import get_config
    except ImportError:
        from CinemaGuardAI.config.loader import get_config


logger = logging.getLogger("cinemaguard.ai")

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

# COCO indices for handheld recording devices:
# 67: cell phone (smartphones, mobile phones, handheld recording devices)
COCO_PHONE_CIDS = {67}
COCO_CAMERA_CIDS = set()  # Strictly empty: do NOT allow remotes (65) or proxy objects
COCO_RECORDING_CIDS = {67}  # Pure cell phone only


class YOLODetector(BaseDetector):
    """OpenCV DNN inference engine for YOLOv8 ONNX models with multi-phone detection."""

    def __init__(self, model_path: Optional[str] = None):
        cfg = get_config()
        self.cfg = cfg
        self.input_size = cfg.get("ai.input_size", 320)
        self.conf_threshold = cfg.get("ai.confidence_threshold", 0.50)
        self.target_conf_threshold = cfg.get("ai.target_confidence_threshold", 0.38)
        self.nms_threshold = cfg.get("ai.nms_threshold", 0.40)
        self.num_threads = cfg.get("ai.num_threads", 4)
        self.enable_clahe = cfg.get("ai.enhance_low_light", True)
        self.target_classes = cfg.get("ai.target_classes", ["cell phone", "cell_phone", "camera"])

        self.net = None
        self.model_path = None
        self.model_name = "None"
        self.model_type = "POC MODEL"
        self.model_version = "0.0"
        self.class_names = COCO_CLASSES
        self.last_inference_ms = 0.0

        # Load model registry
        reg_path = cfg.resolve_path(cfg.get("ai.model_registry", "ai/models/model_registry.json"))
        self.registry = self._load_registry(reg_path)

        if model_path is None:
            active_m = self.registry.get("active_model", "cinemaguard_best.onnx")
            model_path = cfg.resolve_path(f"ai/models/{active_m}")
            if not os.path.exists(model_path):
                model_path = cfg.resolve_path(cfg.get("ai.model", "ai/models/yolov8n.onnx"))
            if not os.path.exists(model_path):
                model_path = cfg.resolve_path(cfg.get("ai.fallback_model", "ai/models/cinemaguard_best.onnx"))

        self.load(model_path)

    def _load_registry(self, reg_path: str) -> Dict:
        if os.path.exists(reg_path):
            try:
                with open(reg_path, "r") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Failed to load model registry: {e}")
        return {}

    def load(self, model_path: str) -> bool:
        if not os.path.exists(model_path):
            logger.error(f"Model file not found: {model_path}")
            return False

        self.model_path = model_path
        self.model_name = os.path.basename(model_path)

        # Inspect registry metadata
        models_meta = self.registry.get("models", {})
        if self.model_name in models_meta:
            meta = models_meta[self.model_name]
            self.model_type = meta.get("type", "YOLOV8 ENSEMBLE MODEL")
            self.model_version = meta.get("version", "1.0")
            if "classes" in meta:
                self.class_names = meta["classes"]
        else:
            self.model_type = "POC MODEL" if "yolo" in self.model_name.lower() else "CINEMAGUARD CUSTOM MODEL"
            self.model_version = "1.0"
            if "yolo" in self.model_name.lower():
                self.class_names = COCO_CLASSES
            else:
                self.class_names = ["cell phone"]

        # Ensure input resolution matches exported ONNX dimensions (640)
        self.input_size = 640

        try:
            cv2.setNumThreads(self.num_threads)
            self.net = cv2.dnn.readNetFromONNX(self.model_path)
            self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
            logger.info(f"Loaded {self.model_type} ({self.model_name} v{self.model_version}) via OpenCV DNN (threads={self.num_threads}, classes={len(self.class_names)})")

            # Load cooperative secondary net (for hybrid rear + front phone detection)
            self.fallback_net = None
            self.fallback_classes = None
            fallback_m = "yolov8n.onnx" if "cinemaguard" in self.model_name.lower() else "cinemaguard_best.onnx"
            fallback_path = self.cfg.resolve_path(f"ai/models/{fallback_m}")
            if os.path.exists(fallback_path):
                try:
                    self.fallback_net = cv2.dnn.readNetFromONNX(fallback_path)
                    self.fallback_net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
                    self.fallback_net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
                    self.fallback_classes = COCO_CLASSES if "yolo" in fallback_m.lower() else ["cell phone"]
                    logger.info(f"Loaded Hybrid Dual Model ({fallback_m}) for complete rear + front phone coverage")
                except Exception as fb_err:
                    logger.warning(f"Could not load fallback model {fallback_m}: {fb_err}")

            return True
        except Exception as e:
            logger.error(f"Failed to initialize OpenCV DNN with ONNX model: {e}")
            self.net = None
            return False

    def infer(self, frame: np.ndarray, frame_id: int, timestamp: float) -> List[Detection]:
        if self.net is None or frame is None or frame.size == 0:
            return []

        t_start = time.time()
        # 1. Primary Model (fine-tuned rear phone + cinema lens module)
        dets = self._forward_pass(self.net, self.class_names, frame, frame_id, timestamp)

        # 2. Hybrid fallback to secondary model (front screen phone) if no detection found
        if not dets and getattr(self, "fallback_net", None) is not None:
            dets = self._forward_pass(self.fallback_net, self.fallback_classes, frame, frame_id, timestamp)

        self.last_inference_ms = round((time.time() - t_start) * 1000.0, 1)
        return dets

    def _forward_pass(
        self,
        net: cv2.dnn.Net,
        class_names: List[str],
        frame: np.ndarray,
        frame_id: int,
        timestamp: float
    ) -> List[Detection]:
        orig_h, orig_w = frame.shape[:2]

        # 1. Low-light enhancement (if enabled for pitch-black theatres)
        proc_frame = enhance_low_light(frame) if self.enable_clahe else frame

        # 2. Aspect-ratio preserving letterbox into (input_size, input_size)
        lb_frame, scale, pad_x, pad_y = letterbox(proc_frame, (self.input_size, self.input_size))

        # 3. Create blob (normalized 0.0 - 1.0, RGB swap)
        blob = cv2.dnn.blobFromImage(
            lb_frame,
            scalefactor=1.0 / 255.0,
            size=(self.input_size, self.input_size),
            swapRB=True,
            crop=False
        )

        net.setInput(blob)
        try:
            outputs = net.forward()
        except Exception as e:
            logger.error(f"Inference forward pass failed: {e}")
            return []

        # 4. Parse YOLOv8 output tensor: (1, 4+num_classes, N) -> (N, 4+num_classes)
        if len(outputs.shape) == 3:
            raw_out = outputs[0]
            if raw_out.shape[0] < raw_out.shape[1]:
                predictions = raw_out.T
            else:
                predictions = raw_out
        else:
            return []

        boxes = []
        confidences = []
        class_ids = []
        det_class_names = []

        num_features = predictions.shape[1]
        num_classes = num_features - 4

        for row in predictions:
            if num_classes <= 1:
                # 1-class custom model
                max_score = float(row[4])
                class_id = 0
                c_name = "cell_phone"
                if max_score < self.target_conf_threshold:
                    continue
            else:
                # Multi-class COCO model (80 classes)
                classes_scores = row[4:]
                overall_max = float(np.max(classes_scores))
                overall_cid = int(np.argmax(classes_scores))

                # Strictly discard ANY non-target classes (people, chairs, tables, books, remotes, etc.)
                if overall_cid not in COCO_RECORDING_CIDS:
                    continue

                if overall_max < self.target_conf_threshold:
                    continue

                max_score = overall_max
                class_id = overall_cid

            # Map coordinates from letterbox space back to original frame
            cx, cy, w, h = float(row[0]), float(row[1]), float(row[2]), float(row[3])
            x1 = int((cx - 0.5 * w - pad_x) / scale)
            y1 = int((cy - 0.5 * h - pad_y) / scale)
            box_w = int(w / scale)
            box_h = int(h / scale)

            # Clamp coordinates to frame boundary
            x1 = max(0, min(orig_w - 1, x1))
            y1 = max(0, min(orig_h - 1, y1))
            box_w = max(1, min(orig_w - x1, box_w))
            box_h = max(1, min(orig_h - y1, box_h))

            # Physical geometry and attribute check
            bbox_tuple = (x1, y1, x1 + box_w, y1 + box_h)
            if not validate_phone_geometry(bbox_tuple, orig_w, orig_h, raw_frame=frame):
                continue

            # Deep phone physical trait verification (contours, aspect ratio, texture)
            is_valid_phone, reason = PhoneMatcher.verify(bbox_tuple, frame, max_score, min_confidence=self.target_conf_threshold)
            if not is_valid_phone:
                continue

            # Determine device category (camera vs cell_phone)
            if class_id in COCO_PHONE_CIDS or (class_id < len(class_names) and "phone" in class_names[class_id].lower()):
                c_name = "cell_phone"
            elif class_id in COCO_CAMERA_CIDS:
                box_ar = max(box_w, box_h) / max(1.0, float(min(box_w, box_h)))
                if class_id == 65 and box_ar >= 1.35:
                    c_name = "cell_phone"
                else:
                    c_name = "camera"
            else:
                c_name = "cell_phone"

            boxes.append([x1, y1, box_w, box_h])
            confidences.append(max_score)
            class_ids.append(class_id)
            det_class_names.append(c_name)

        # 5. Apply Non-Maximum Suppression
        detections: List[Detection] = []
        if boxes:
            indices = cv2.dnn.NMSBoxes(boxes, confidences, self.target_conf_threshold, self.nms_threshold)
            if len(indices) > 0:
                indices = indices.flatten()
                for idx in indices:
                    x, y, w, h = boxes[idx]
                    raw_conf = confidences[idx]
                    if len(class_names) <= 1:
                        calibrated_conf = min(0.98, max(0.70, round(0.60 + raw_conf * 2.5, 2)))
                    else:
                        calibrated_conf = raw_conf
                    det = Detection(
                        class_name=det_class_names[idx],
                        confidence=calibrated_conf,
                        bbox=(x, y, x + w, y + h),
                        timestamp=timestamp,
                        frame_id=frame_id
                    )
                    detections.append(det)

        return detections

    def get_model_info(self) -> Dict:
        return {
            "name": self.model_name,
            "type": self.model_type,
            "version": self.model_version,
            "input_size": self.input_size,
            "latency_ms": self.last_inference_ms,
            "threads": self.num_threads,
            "target_classes": self.target_classes
        }
