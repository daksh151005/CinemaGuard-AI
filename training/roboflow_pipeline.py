#!/usr/bin/env python3
"""
CinemaGuard AI — Roboflow Dataset Auto-Labeler & Model Trainer
Uses your Roboflow Serverless Workflow (general-segmentation-api) to:
1. Auto-label raw cinema/phone images into YOLO annotation format.
2. Augment and merge new samples into training/yolo_dataset.
3. Fine-tune YOLOv8 and automatically export the high-accuracy ONNX model
   for deployment to the Raspberry Pi.
"""

import os
import sys
import glob
import json
import shutil
import cv2
from pathlib import Path

# NumPy 2.x trapz patch for Ultralytics
import numpy as np
if not hasattr(np, "trapz") and hasattr(np, "trapezoid"):
    np.trapz = np.trapezoid

# PyTorch 2.6+ weights_only compatibility patch
os.environ["TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD"] = "1"
import torch

_orig_torch_load = torch.load
def _patched_torch_load(*args, **kwargs):
    if "weights_only" not in kwargs:
        kwargs["weights_only"] = False
    return _orig_torch_load(*args, **kwargs)
torch.load = _patched_torch_load

try:
    from ultralytics.nn.tasks import DetectionModel
    torch.serialization.add_safe_globals([DetectionModel])
except Exception:
    pass

from inference_sdk import InferenceHTTPClient, InferenceConfiguration
from ultralytics import YOLO

# Project paths
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YOLO_DATASET_DIR = os.path.join(PROJECT_ROOT, "training", "yolo_dataset")
DATA_YAML = os.path.join(YOLO_DATASET_DIR, "data.yaml")
RUNS_DIR = os.path.join(PROJECT_ROOT, "training", "runs")

# Roboflow Configuration
ROBOFLOW_API_URL = "https://serverless.roboflow.com"
ROBOFLOW_API_KEY = os.environ.get("ROBOFLOW_API_KEY", "YOUR_ROBOFLOW_API_KEY")
WORKSPACE_NAME = os.environ.get("ROBOFLOW_WORKSPACE", "your-workspace")
WORKFLOW_ID = os.environ.get("ROBOFLOW_WORKFLOW_ID", "general-segmentation-api")
CLASS_PROMPT = "phone-qaR7"


def get_roboflow_client():
    """Initializes authenticated Roboflow Inference Client."""
    return InferenceHTTPClient(
        api_url=ROBOFLOW_API_URL,
        api_key=ROBOFLOW_API_KEY
    ).configure(InferenceConfiguration(
        api_key_transport="header"
    ))


def annotate_image_with_roboflow(client, image_path: str, confidence_threshold: float = 0.5):
    """
    Sends an image to the Roboflow workflow and converts output to YOLO format:
    List of (class_id, x_center, y_center, width, height, confidence)
    """
    try:
        result = client.run_workflow(
            workspace_name=WORKSPACE_NAME,
            workflow_id=WORKFLOW_ID,
            images={"image": image_path},
            parameters={"classes": CLASS_PROMPT},
            use_cache=True
        )

        if not result or len(result) == 0:
            return []

        res = result[0]
        preds_data = res.get("predictions", {})
        img_info = preds_data.get("image", {})
        img_w = img_info.get("width")
        img_h = img_info.get("height")

        if not img_w or not img_h:
            img = cv2.imread(image_path)
            if img is not None:
                img_h, img_w = img.shape[:2]
            else:
                return []

        yolo_boxes = []
        for p in preds_data.get("predictions", []):
            conf = float(p.get("confidence", 0.0))
            if conf < confidence_threshold:
                continue

            cx = float(p.get("x", 0.0)) / img_w
            cy = float(p.get("y", 0.0)) / img_h
            bw = float(p.get("width", 0.0)) / img_w
            bh = float(p.get("height", 0.0)) / img_h

            # Clip normalized coords to [0, 1]
            cx = max(0.0, min(1.0, cx))
            cy = max(0.0, min(1.0, cy))
            bw = max(0.0, min(1.0, bw))
            bh = max(0.0, min(1.0, bh))

            yolo_boxes.append((0, cx, cy, bw, bh, conf))

        return yolo_boxes

    except Exception as e:
        print(f"Error annotating {image_path}: {e}")
        return []


def auto_annotate_directory(input_dir: str, output_train_dir: str = None, min_conf: float = 0.6):
    """
    Processes all images in input_dir, labels them using the Roboflow Workflow,
    and saves images + YOLO .txt annotations to training/yolo_dataset.
    """
    client = get_roboflow_client()

    images_train = os.path.join(YOLO_DATASET_DIR, "images", "train")
    labels_train = os.path.join(YOLO_DATASET_DIR, "labels", "train")
    os.makedirs(images_train, exist_ok=True)
    os.makedirs(labels_train, exist_ok=True)

    extensions = ("*.jpg", "*.jpeg", "*.png", "*.webp")
    image_files = []
    for ext in extensions:
        image_files.extend(glob.glob(os.path.join(input_dir, "**", ext), recursive=True))

    print(f"\nFound {len(image_files)} images in {input_dir}")
    print(f"Labeling via Roboflow Workflow '{WORKFLOW_ID}' (Prompt: {CLASS_PROMPT})...\n")

    labeled_count = 0
    box_count = 0

    for idx, img_path in enumerate(image_files, 1):
        filename = os.path.basename(img_path)
        base_name, _ = os.path.splitext(filename)

        boxes = annotate_image_with_roboflow(client, img_path, confidence_threshold=min_conf)
        if not boxes:
            print(f"[{idx}/{len(image_files)}] No phone detected in {filename} (skipped)")
            continue

        # Save copied image
        dest_img = os.path.join(images_train, f"rf_{filename}")
        shutil.copyfile(img_path, dest_img)

        # Write YOLO label file
        dest_txt = os.path.join(labels_train, f"rf_{base_name}.txt")
        with open(dest_txt, "w") as f:
            for cls_id, cx, cy, bw, bh, conf in boxes:
                f.write(f"{cls_id} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}\n")

        labeled_count += 1
        box_count += len(boxes)
        print(f"[{idx}/{len(image_files)}] Labeled {filename} -> {len(boxes)} phone(s) (conf: {boxes[0][5]:.2f})")

    print(f"\nAuto-Annotation Complete!")
    print(f"  Total images processed: {len(image_files)}")
    print(f"  Successfully labeled:   {labeled_count}")
    print(f"  Total phone boxes:      {box_count}")


def train_and_export_onnx(epochs: int = 50, batch_size: int = 16):
    """
    Fine-tunes YOLOv8 with cinema low-light augmentations and exports ONNX for Raspberry Pi.
    """
    print("\n" + "=" * 65)
    print("      CINEMAGUARD AI — RETRAINING WITH ROBOFLOW LABELS")
    print("=" * 65)

    base_weights = os.path.join(PROJECT_ROOT, "yolov8n.pt")
    if not os.path.exists(base_weights):
        base_weights = "yolov8n.pt"

    model = YOLO(base_weights)

    # Train model
    results = model.train(
        data=DATA_YAML,
        epochs=epochs,
        imgsz=640,
        batch=batch_size,
        device="mps" if torch_has_mps() else "cpu",
        project=RUNS_DIR,
        name="cinemaguard_roboflow_boosted",
        exist_ok=True,
        workers=4,
        hsv_h=0.015,
        hsv_s=0.7,
        hsv_v=0.6,
        degrees=15.0,
        translate=0.12,
        scale=0.55,
        erasing=0.2,
        fliplr=0.5,
        verbose=True
    )

    best_pt = os.path.join(RUNS_DIR, "cinemaguard_roboflow_boosted", "weights", "best.pt")
    if not os.path.exists(best_pt):
        best_pt = os.path.join(RUNS_DIR, "cinemaguard_roboflow_boosted", "weights", "last.pt")

    print("\n" + "=" * 65)
    print(f"Training completed! Checkpoint: {best_pt}")
    print("Exporting to ONNX format (imgsz=640)...")
    print("=" * 65)

    best_model = YOLO(best_pt)
    onnx_path = best_model.export(format="onnx", imgsz=640, simplify=True)

    # Copy to root and deployment directories
    prod_onnx = os.path.join(PROJECT_ROOT, "cinemaguard_best.onnx")
    shutil.copyfile(onnx_path, prod_onnx)
    print(f"\nProduction ONNX Model updated at: {prod_onnx}")
    print("Ready to deploy to Raspberry Pi via: python3 scripts/remote_restart.py")


def torch_has_mps():
    try:
        import torch
        return torch.backends.mps.is_available()
    except Exception:
        return False


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="CinemaGuard Roboflow Training Pipeline")
    parser.add_argument("--annotate-dir", type=str, help="Directory containing raw images to auto-annotate")
    parser.add_argument("--train", action="store_true", help="Train custom YOLO model on the labeled dataset")
    parser.add_argument("--epochs", type=int, default=50, help="Number of training epochs (default: 50)")
    parser.add_argument("--test-image", type=str, help="Test Roboflow workflow on a single image")
    args = parser.parse_args()

    if args.test_image:
        client = get_roboflow_client()
        boxes = annotate_image_with_roboflow(client, args.test_image, confidence_threshold=0.4)
        print(f"Detections for {args.test_image}:")
        for b in boxes:
            print(f"  Phone detected: confidence={b[5]:.3f}, bbox=[cx={b[1]:.2f}, cy={b[2]:.2f}, w={b[3]:.2f}, h={b[4]:.2f}]")

    elif args.annotate_dir:
        auto_annotate_directory(args.annotate_dir)
        if args.train:
            train_and_export_onnx(epochs=args.epochs)

    elif args.train:
        train_and_export_onnx(epochs=args.epochs)

    else:
        parser.print_help()
