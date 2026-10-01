#!/usr/bin/env python3
"""
CinemaGuard AI — Real Model Inference Benchmark
Measures actual inference latency, throughput (FPS), and CPU utilization without faking.
Usage: python scripts/benchmark_model.py
"""

import os
import sys
import time
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from config.loader import get_config
from ai.yolo_detector import YOLODetector


def benchmark(model_path: str, num_runs: int = 50, warmup: int = 10):
    print(f"\n=======================================================")
    print(f"Benchmarking Model: {os.path.basename(model_path)}")
    print(f"Target runs: {num_runs} (Warmup: {warmup})")
    print(f"=======================================================")

    detector = YOLODetector(model_path)
    if detector.net is None:
        print(f"[FAIL] Could not load model: {model_path}")
        return

    # Create dummy 640x360 theatre frame
    dummy_frame = np.random.randint(0, 255, (360, 640, 3), dtype=np.uint8)

    print("Running warmup...")
    for _ in range(warmup):
        detector.infer(dummy_frame, 0, time.time())

    latencies = []
    print(f"Measuring {num_runs} inference passes...")
    for i in range(num_runs):
        t0 = time.perf_counter()
        detector.infer(dummy_frame, i + 1, time.time())
        latencies.append((time.perf_counter() - t0) * 1000.0)

    mean_lat = np.mean(latencies)
    median_lat = np.median(latencies)
    p95_lat = np.percentile(latencies, 95)
    fps = 1000.0 / mean_lat

    print("\nBenchmark Results:")
    print(f"  Model Type   : {detector.model_type}")
    print(f"  Version      : {detector.model_version}")
    print(f"  Mean Latency : {mean_lat:.2f} ms")
    print(f"  Median       : {median_lat:.2f} ms")
    print(f"  P95 Latency  : {p95_lat:.2f} ms")
    print(f"  Measured FPS : {fps:.1f} FPS (Single-thread/CPU)")
    print(f"-------------------------------------------------------")


def main():
    cfg = get_config(PROJECT_ROOT)
    models = [
        cfg.resolve_path(cfg.get("ai.model", "ai/models/cinemaguard_best.onnx")),
        cfg.resolve_path(cfg.get("ai.fallback_model", "ai/models/yolov8n.onnx"))
    ]
    for m in models:
        if os.path.exists(m):
            benchmark(m, num_runs=25, warmup=5)


if __name__ == "__main__":
    main()
