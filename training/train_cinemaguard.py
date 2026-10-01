"""
CinemaGuard AI — Custom YOLOv8 Fine-Tuning Script
Fine-tunes YOLOv8n on specialized cellphone and handheld device dataset.
Patches NumPy 2.x trapz compatibility and exports best model to ONNX for Pi deployment.
"""

import os
import sys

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
DATA_YAML = os.path.join(PROJECT_ROOT, "training", "yolo_dataset", "data.yaml")
RUNS_DIR = os.path.join(PROJECT_ROOT, "training", "runs")
BASE_WEIGHTS = os.path.join(PROJECT_ROOT, "yolov8n.pt")


def main():
    print("=" * 65)
    print("      CINEMAGUARD AI — CUSTOM YOLOV8 MODEL FINE-TUNING")
    print("=" * 65)
    print(f"Data config: {DATA_YAML}")
    print(f"Base weights: {BASE_WEIGHTS}")

    model = YOLO(BASE_WEIGHTS)

    # Phones seen from their back are usually small, dark, and partly occluded.
    # Train at the same 640px resolution used in production and long enough for
    # the model to learn those details.  Do not publish a 90% claim until the
    # held-out back-phone test set passes it.
    results = model.train(
        data=DATA_YAML,
        epochs=100,
        imgsz=640,
        batch=16,
        device="mps",
        project=RUNS_DIR,
        name="cinemaguard_cinema_v2",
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

    best_pt = os.path.join(RUNS_DIR, "cinemaguard_cinema_v2", "weights", "best.pt")
    if not os.path.exists(best_pt):
        best_pt = os.path.join(RUNS_DIR, "cinemaguard_cinema_v2", "weights", "last.pt")

    print("\n" + "=" * 65)
    print(f"Cinema training completed! Best checkpoint: {best_pt}")
    print("Exporting trained model to ONNX (imgsz=640)...")
    print("=" * 65)

    best_model = YOLO(best_pt)
    onnx_path = best_model.export(format="onnx", imgsz=640, simplify=True)
    print(f"Exported ONNX model: {onnx_path}")

    # Copy to pi/ai/models/yolov8n.onnx and root
    import shutil
    target_pi = os.path.join(PROJECT_ROOT, "pi", "ai", "models", "yolov8n.onnx")
    target_root = os.path.join(PROJECT_ROOT, "yolov8n.onnx")
    shutil.copyfile(onnx_path, target_pi)
    shutil.copyfile(onnx_path, target_root)
    print(f"Updated production model at: {target_pi}")

    print(f"Successfully deployed new custom model to: {target_pi}")
    print("=" * 65)
    print("Ready to deploy to Raspberry Pi!")
    print("Run: ./scripts/deploy_to_pi.sh")
    print("=" * 65)


if __name__ == "__main__":
    main()
