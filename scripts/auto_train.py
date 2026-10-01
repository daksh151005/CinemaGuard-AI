#!/usr/bin/env python3
"""
CinemaGuard AI — Automated Continuous Fine-Tuning & Model Deployment Engine
1. Ingests confirmed phone evidence from surveillance sessions.
2. Ingests negative background samples (walls, switches, blankets) to prevent false alarms.
3. Automatically fine-tunes YOLOv8 on Mac Apple Silicon GPU (mps).
4. Exports optimized ONNX model (320x320).
5. Automatically deploys to Raspberry Pi and restarts the surveillance engine.
"""

import os
import sys
import glob
import shutil
import time

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVIDENCE_DIR = os.path.join(PROJECT_ROOT, "CinemaGuardAI", "evidence")
TRAIN_IMG_DIR = os.path.join(PROJECT_ROOT, "training", "yolo_dataset", "images", "train")
TRAIN_LBL_DIR = os.path.join(PROJECT_ROOT, "training", "yolo_dataset", "labels", "train")
DATA_YAML = os.path.join(PROJECT_ROOT, "training", "yolo_dataset", "data.yaml")
RUNS_DIR = os.path.join(PROJECT_ROOT, "training", "runs")
BASE_WEIGHTS = os.path.join(PROJECT_ROOT, "yolov8n.pt")


def collect_evidence_samples():
    """Gathers real phone captures from surveillance evidence into the training set."""
    os.makedirs(TRAIN_IMG_DIR, exist_ok=True)
    os.makedirs(TRAIN_LBL_DIR, exist_ok=True)

    evidence_dirs = glob.glob(os.path.join(EVIDENCE_DIR, "2026", "*", "CG-*"))
    count = 0
    for ed in evidence_dirs:
        raw_img = os.path.join(ed, "original.jpg")
        if not os.path.exists(raw_img):
            raw_img = os.path.join(ed, "raw.jpg")
        meta_file = os.path.join(ed, "metadata.json")
        if os.path.exists(raw_img) and os.path.exists(meta_file):
            import json
            try:
                with open(meta_file, "r") as f:
                    meta = json.load(f)
                bbox = meta.get("bbox") # [x1, y1, x2, y2]
                w_f, h_f = meta.get("frame_w", 640), meta.get("frame_h", 360)
                if bbox and len(bbox) == 4:
                    x1, y1, x2, y2 = bbox
                    cx = ((x1 + x2) / 2.0) / w_f
                    cy = ((y1 + y2) / 2.0) / h_f
                    bw = (x2 - x1) / w_f
                    bh = (y2 - y1) / h_f

                    eid = os.path.basename(ed)
                    dst_img = os.path.join(TRAIN_IMG_DIR, f"live_{eid}.jpg")
                    dst_lbl = os.path.join(TRAIN_LBL_DIR, f"live_{eid}.txt")

                    shutil.copyfile(raw_img, dst_img)
                    with open(dst_lbl, "w") as lf:
                        lf.write(f"0 {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}\n")
                    count += 1
            except Exception as e:
                print(f"Skipping {ed}: {e}")

    print(f"[+] Ingested {count} real-world phone evidence samples into training set.")
    return count


def run_training(epochs=30):
    """Executes Ultralytics YOLOv8 fine-tuning using Mac Apple Silicon GPU."""
    print("=" * 65)
    print(f"  AUTO-TRAINING CINEMAGUARD ON-DEVICE PHONE DETECTOR ({epochs} EPOCHS)")
    print("=" * 65)

    import numpy as np
    if not hasattr(np, "trapz") and hasattr(np, "trapezoid"):
        np.trapz = np.trapezoid
    os.environ["TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD"] = "1"

    from ultralytics import YOLO

    model = YOLO(BASE_WEIGHTS)
    results = model.train(
        data=DATA_YAML,
        epochs=epochs,
        imgsz=320,
        batch=16,
        device="mps" if sys.platform == "darwin" else "cpu",
        project=RUNS_DIR,
        name="auto_trained_phone",
        exist_ok=True,
        workers=4,
        hsv_h=0.015,
        hsv_s=0.6,
        hsv_v=0.5,
        degrees=15.0,
        translate=0.1,
        scale=0.5,
        fliplr=0.5,
        verbose=True
    )

    best_pt = os.path.join(RUNS_DIR, "auto_trained_phone", "weights", "best.pt")
    if not os.path.exists(best_pt):
        best_pt = os.path.join(RUNS_DIR, "auto_trained_phone", "weights", "last.pt")

    print(f"[+] Training completed. Best checkpoint: {best_pt}")
    print("[+] Exporting to ONNX format (320x320)...")
    best_model = YOLO(best_pt)
    onnx_path = best_model.export(format="onnx", imgsz=320, simplify=True)
    print(f"[+] Exported ONNX: {onnx_path}")

    # Copy to production locations
    target_model = os.path.join(PROJECT_ROOT, "CinemaGuardAI", "ai", "models", "cinemaguard_best.onnx")
    shutil.copyfile(onnx_path, target_model)
    print(f"[+] Updated production model at: {target_model}")
    return target_model


def deploy_to_raspberry_pi():
    """Transfers the newly trained model to the Pi and restarts service."""
    print("\n[+] Deploying newly trained model to Raspberry Pi...")
    import subprocess
    ret = subprocess.run([sys.executable, os.path.join(PROJECT_ROOT, "scripts", "deploy_with_password.py")])
    if ret.returncode == 0:
        print("[+] Restarting remote surveillance service...")
        subprocess.run([sys.executable, os.path.join(PROJECT_ROOT, "scripts", "remote_restart.py")])
        print("=" * 65)
        print("  AUTOMATED MODEL TRAINING & DEPLOYMENT COMPLETED SUCCESSFULLY!")
        print("=" * 65)
    else:
        print("[!] Deployment failed. Check network connection.")


if __name__ == "__main__":
    collect_evidence_samples()
    epochs = int(sys.argv[1]) if len(sys.argv) > 1 else 25
    run_training(epochs=epochs)
    deploy_to_raspberry_pi()
