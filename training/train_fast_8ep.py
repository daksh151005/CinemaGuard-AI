"""
CinemaGuard AI — Fast 8-Epoch Rear-Phone Fine-Tuning & Export
Runs in ~90 seconds on Apple Silicon GPU (MPS) and exports to ONNX.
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
    print("   CINEMAGUARD AI — FAST 8-EPOCH REAR-PHONE FINE-TUNING")
    print("=" * 65)

    model = YOLO(BASE_WEIGHTS)

    results = model.train(
        data=DATA_YAML,
        epochs=8,
        imgsz=480,
        batch=16,
        device="mps",
        project=RUNS_DIR,
        name="cinemaguard_fast_8ep",
        exist_ok=True,
        workers=0,
        lr0=0.01,
        lrf=0.05,
        warmup_epochs=1,
        verbose=True
    )

    best_pt = os.path.join(RUNS_DIR, "cinemaguard_fast_8ep", "weights", "best.pt")
    if not os.path.exists(best_pt):
        best_pt = os.path.join(RUNS_DIR, "cinemaguard_fast_8ep", "weights", "last.pt")

    print("\n" + "=" * 65)
    print(f"Fast training completed! Checkpoint: {best_pt}")
    print("Exporting trained model to ONNX (imgsz=480, dynamic=True)...")
    print("=" * 65)

    best_model = YOLO(best_pt)
    onnx_path = best_model.export(format="onnx", imgsz=480, dynamic=True, simplify=True)
    print(f"Exported ONNX model: {onnx_path}")

    target_cinemaguard = os.path.join(PROJECT_ROOT, "CinemaGuardAI", "ai", "models", "cinemaguard_best.onnx")
    target_root = os.path.join(PROJECT_ROOT, "cinemaguard_best.onnx")
    shutil.copyfile(onnx_path, target_cinemaguard)
    shutil.copyfile(onnx_path, target_root)
    print(f"Saved to {target_cinemaguard}")

    # Test on the 5 references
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
    eval_model = YOLO(target_cinemaguard)
    for p in test_images:
        res = eval_model.predict(p, conf=0.15, imgsz=480, verbose=False)[0]
        fname = os.path.basename(p)
        print(f"\n{fname}: {len(res.boxes)} detection(s)")
        for b in res.boxes:
            xyxy = [round(x, 1) for x in b.xyxy[0].tolist()]
            conf = round(float(b.conf[0]), 3)
            print(f"  -> Conf: {conf:.3f}, BBox: {xyxy}")


if __name__ == "__main__":
    main()
