"""
CinemaGuard AI — Rear-Phone Model Fine-Tuning & Export Script
Fine-tunes YOLOv8n on the rear-phone dataset using Apple Silicon MPS acceleration.
Exports best checkpoint to ONNX (imgsz=640) for edge deployment on Raspberry Pi 4.
"""

import os
import sys
import shutil

# Patch NumPy 2.x compatibility for Ultralytics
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

from ultralytics import YOLO

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_YAML = os.path.join(PROJECT_ROOT, "training", "rear_phone_dataset", "data.yaml")
RUNS_DIR = os.path.join(PROJECT_ROOT, "training", "runs")
BASE_WEIGHTS = os.path.join(PROJECT_ROOT, "yolov8n.pt")


def main():
    print("=" * 65)
    print("   CINEMAGUARD AI — REAR-PHONE YOLOv8n FINE-TUNING (MPS)")
    print("=" * 65)
    print(f"Data config:  {DATA_YAML}")
    print(f"Base weights: {BASE_WEIGHTS}")

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    print(f"Training on device: {device.upper()}")

    model = YOLO(BASE_WEIGHTS)

    results = model.train(
        data=DATA_YAML,
        epochs=60,
        imgsz=640,
        batch=16,
        device=device,
        project=RUNS_DIR,
        name="cinemaguard_rear_phone_v1",
        exist_ok=True,
        workers=2,
        hsv_h=0.015,
        hsv_s=0.5,
        hsv_v=0.4,
        degrees=10.0,
        translate=0.10,
        scale=0.25,
        fliplr=0.5,
        patience=25,
        verbose=True
    )

    best_pt = os.path.join(RUNS_DIR, "cinemaguard_rear_phone_v1", "weights", "best.pt")
    if not os.path.exists(best_pt):
        best_pt = os.path.join(RUNS_DIR, "cinemaguard_rear_phone_v1", "weights", "last.pt")

    print("\n" + "=" * 65)
    print(f"Training completed! Best checkpoint: {best_pt}")
    print("Exporting trained model to ONNX (imgsz=640, simplify=True)...")
    print("=" * 65)

    best_model = YOLO(best_pt)
    onnx_path = best_model.export(format="onnx", imgsz=640, simplify=True)
    print(f"Exported ONNX model: {onnx_path}")

    # Copy to project model locations
    target_cinemaguard = os.path.join(PROJECT_ROOT, "CinemaGuardAI", "ai", "models", "cinemaguard_best.onnx")
    target_root = os.path.join(PROJECT_ROOT, "cinemaguard_best.onnx")
    target_pi_dir = os.path.join(PROJECT_ROOT, "pi", "ai", "models", "yolov8n.onnx")

    shutil.copyfile(onnx_path, target_cinemaguard)
    shutil.copyfile(onnx_path, target_root)
    shutil.copyfile(onnx_path, target_pi_dir)
    print(f"Updated production model at: {target_cinemaguard}")

    # Run verification on the 5 original reference images
    print("\n" + "=" * 65)
    print("VERIFYING MODEL ON REAL REFERENCE IMAGES & LIVE PI BACKGROUND")
    print("=" * 65)
    
    test_images = [
        os.path.join("/Users/dakshkumar/.gemini/antigravity/brain/3dc14266-2c75-4c77-8320-427317f40279/.user_uploaded", f)
        for f in [
            "media_1793087681260_711c413e.png",
            "media_1793087687639_e790dc25.png",
            "media_1793087694213_abd92044.png",
            "media_1793087712246_a7a96894.png",
            "media_1793087721172_3547b6e5.png"
        ]
    ]
    if os.path.exists("/tmp/live_pi_frame.jpg"):
        test_images.append("/tmp/live_pi_frame.jpg")

    eval_model = YOLO(target_cinemaguard)
    for p in test_images:
        res = eval_model.predict(p, conf=0.25, imgsz=640, verbose=False)[0]
        fname = os.path.basename(p)
        print(f"\n{fname}: {len(res.boxes)} detection(s)")
        for b in res.boxes:
            xyxy = [round(x, 1) for x in b.xyxy[0].tolist()]
            conf = round(float(b.conf[0]), 3)
            print(f"  -> Conf: {conf:.3f}, BBox: {xyxy}")

    print("\n" + "=" * 65)
    print("Ready to deploy to Raspberry Pi!")
    print("=" * 65)


if __name__ == "__main__":
    main()
