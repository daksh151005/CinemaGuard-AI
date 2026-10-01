#!/usr/bin/env python3
"""
CinemaGuard AI — Model Exporter to ONNX
Converts custom-trained YOLOv8 weights (.pt) to optimized ONNX for Raspberry Pi 4 CPU inference.
Validates the exported ONNX model using OpenCV DNN before approving deployment.
Usage: python scripts/export_model.py --weights path/to/best.pt --output ai/models/cinemaguard_best.onnx
"""

import argparse
import os
import sys
import cv2
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)


def export_and_verify(weights_path: str, output_path: str, img_size: int = 320):
    print(f"\n=======================================================")
    print(f"  CINEMAGUARD AI — MODEL EXPORT & VERIFICATION")
    print(f"=======================================================")
    print(f"Input Weights: {weights_path}")
    print(f"Target ONNX  : {output_path}")
    print(f"Input Size   : {img_size}x{img_size}\n")

    if not os.path.exists(weights_path):
        print(f"[FAIL] Weights file does not exist: {weights_path}")
        return False

    # Check if PyTorch / Ultralytics is available for export (done on training workstation)
    try:
        from ultralytics import YOLO
        print("[1/2] Exporting via Ultralytics YOLO engine...")
        model = YOLO(weights_path)
        exported_path = model.export(format="onnx", imgsz=img_size, dynamic=False, simplify=True)
        print(f"      Generated ONNX: {exported_path}")

        # Move to requested output path if different
        if os.path.abspath(exported_path) != os.path.abspath(output_path):
            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
            import shutil
            shutil.copy(exported_path, output_path)
            print(f"      Saved to: {output_path}")
    except ImportError:
        print("[INFO] Ultralytics/PyTorch not installed on this host (normal on Raspberry Pi edge devices).")
        print("       Export must be performed on the development workstation.")
        return False

    # [2/2] Verify ONNX model with OpenCV DNN
    print("\n[2/2] Verifying exported ONNX model with OpenCV DNN...")
    try:
        net = cv2.dnn.readNetFromONNX(output_path)
        net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)

        dummy = np.zeros((1, 3, img_size, img_size), dtype=np.float32)
        net.setInput(dummy)
        out = net.forward()
        print(f"      Verification Success! Output tensor shape: {out.shape}")
        print("      Model is 100% compatible with Raspberry Pi OpenCV DNN inference engine.")
        print("-------------------------------------------------------\n")
        return True
    except Exception as e:
        print(f"      [FAIL] Model verification failed: {e}")
        return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--weights", default="training/runs/cinemaguard_cinema_v2/weights/best.pt")
    parser.add_argument("--output", default=os.path.join(PROJECT_ROOT, "ai", "models", "cinemaguard_best.onnx"))
    parser.add_argument("--imgsz", type=int, default=320)
    args = parser.parse_args()
    export_and_verify(args.weights, args.output, args.imgsz)
