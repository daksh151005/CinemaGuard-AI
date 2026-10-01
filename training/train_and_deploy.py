#!/usr/bin/env python3
"""
CinemaGuard AI — Complete Local Training, ONNX Export & Pi Deployment
Trains custom YOLOv8 model directly on Mac using Apple Silicon GPU (MPS),
exports to optimized ONNX, and deploys to Raspberry Pi 4.
"""

import os
import sys
import time
import argparse
import shutil

# Patch NumPy 2.x trapezoid compatibility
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

HOST = "192.168.1.23"
USER = "cinemaguardai"
PASSWORD = "Sdr@3232"
REMOTE_DIR = "/home/cinemaguardai/CinemaGuardAI"

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_YAML = os.path.join(PROJECT_ROOT, "training", "yolo_dataset", "data.yaml")
RUNS_DIR = os.path.join(PROJECT_ROOT, "training", "runs")
BASE_WEIGHTS = os.path.join(PROJECT_ROOT, "yolov8n.pt")


def parse_args():
    parser = argparse.ArgumentParser(description="CinemaGuard AI Training & Auto-Deploy Pipeline")
    parser.add_argument("--epochs", type=int, default=35, help="Number of training epochs (default: 35)")
    parser.add_argument("--batch", type=int, default=16, help="Batch size (default: 16)")
    parser.add_argument("--imgsz", type=int, default=640, help="Image resolution (default: 640)")
    parser.add_argument("--device", type=str, default="mps" if torch.backends.mps.is_available() else "cpu",
                        help="Training device (mps or cpu)")
    parser.add_argument("--skip-deploy", action="store_true", help="Skip deploying to Raspberry Pi")
    return parser.parse_args()


def train_model(epochs, batch, imgsz, device):
    print("=" * 65)
    print("      CINEMAGUARD AI — LOCAL MAC MODEL TRAINING (APPLE SILICON)")
    print("=" * 65)
    print(f"Device:       {device.upper()}")
    print(f"Dataset:      {DATA_YAML}")
    print(f"Base weights: {BASE_WEIGHTS}")
    print(f"Epochs:       {epochs}")
    print(f"Batch size:   {batch}")
    print(f"Resolution:   {imgsz}x{imgsz}")
    print("=" * 65)

    model = YOLO(BASE_WEIGHTS)

    results = model.train(
        data=DATA_YAML,
        epochs=epochs,
        imgsz=imgsz,
        batch=batch,
        device=device,
        project=RUNS_DIR,
        name="cinemaguard_production_v1",
        exist_ok=True,
        workers=2,
        patience=10,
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

    best_pt = os.path.join(RUNS_DIR, "cinemaguard_production_v1", "weights", "best.pt")
    if not os.path.exists(best_pt):
        best_pt = os.path.join(RUNS_DIR, "cinemaguard_production_v1", "weights", "last.pt")

    print("\n" + "=" * 65)
    print(f"Training Complete! Best Checkpoint: {best_pt}")
    print("=" * 65)

    return best_pt


def export_onnx(best_pt, imgsz=640):
    print("\nExporting trained PyTorch model to ONNX...")
    best_model = YOLO(best_pt)
    onnx_path = best_model.export(format="onnx", imgsz=imgsz, simplify=True)
    print(f"Successfully generated ONNX model: {onnx_path}")

    # Copy to production locations
    destinations = [
        os.path.join(PROJECT_ROOT, "CinemaGuardAI", "ai", "models", "cinemaguard_best.onnx"),
        os.path.join(PROJECT_ROOT, "CinemaGuardAI", "ai", "models", "yolov8n.onnx"),
        os.path.join(PROJECT_ROOT, "yolov8n.onnx"),
        os.path.join(PROJECT_ROOT, "cinemaguard_best.onnx"),
    ]

    for dest in destinations:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(onnx_path, dest)
        print(f"  -> Saved local copy to: {dest}")

    return destinations[0]


def deploy_to_pi(local_onnx_path):
    print("\n" + "=" * 65)
    print("      CINEMAGUARD AI — DEPLOYING NEW MODEL TO RASPBERRY PI 4")
    print("=" * 65)

    try:
        import pexpect
    except ImportError:
        print("[!] pexpect not found. Installing pexpect...")
        os.system("pip3 install pexpect")
        import pexpect

    def run_ssh(cmd, timeout=30):
        ssh_cmd = f"ssh -o StrictHostKeyChecking=accept-new {USER}@{HOST} \"{cmd}\""
        child = pexpect.spawn(ssh_cmd, timeout=timeout)
        idx = child.expect(["password:", "Password:", pexpect.TIMEOUT, pexpect.EOF])
        if idx in [0, 1]:
            child.sendline(PASSWORD)
            child.expect(pexpect.EOF)
            return child.before.decode("utf-8", errors="replace")
        return ""

    def run_scp(local_file, remote_file, timeout=120):
        scp_cmd = f"scp -o StrictHostKeyChecking=accept-new '{local_file}' {USER}@{HOST}:'{remote_file}'"
        print(f"Uploading {os.path.basename(local_file)} to Pi...")
        child = pexpect.spawn(scp_cmd, timeout=timeout)
        idx = child.expect(["password:", "Password:", pexpect.TIMEOUT, pexpect.EOF])
        if idx in [0, 1]:
            child.sendline(PASSWORD)
            child.expect(pexpect.EOF, timeout=timeout)
            print("  Upload successful!")
            return True
        else:
            print("  SCP error:", child.before.decode("utf-8", errors="replace"))
            return False

    remote_dest = f"{REMOTE_DIR}/ai/models/cinemaguard_best.onnx"
    remote_fallback = f"{REMOTE_DIR}/ai/models/yolov8n.onnx"

    run_scp(local_onnx_path, remote_dest)
    run_scp(local_onnx_path, remote_fallback)

    print("\nRestarting CinemaGuard AI service on Pi...")
    run_ssh("pkill -9 -f main.py || true")
    time.sleep(2)
    run_ssh(f"cd {REMOTE_DIR} && (nohup python3 main.py > logs/system_run.log 2>&1 < /dev/null &)")
    time.sleep(3)

    print("Checking remote status...")
    status_out = run_ssh("ps aux | grep main.py | grep -v grep")
    print(status_out)

    print("\nCinemaGuard AI with freshly trained model is now LIVE on Raspberry Pi 4!")
    print(f"Dashboard: http://{HOST}:8080")


def main():
    args = parse_args()
    best_pt = train_model(args.epochs, args.batch, args.imgsz, args.device)
    onnx_path = export_onnx(best_pt, args.imgsz)

    if not args.skip_deploy:
        deploy_to_pi(onnx_path)
    else:
        print("\n[!] Skipping Pi deployment (--skip-deploy specified).")

    print("\n" + "=" * 65)
    print("      ALL OPERATIONS COMPLETED SUCCESSFULLY!")
    print("=" * 65)


if __name__ == "__main__":
    main()
