"""
CinemaGuard AI — Inference Benchmark Utility
Tests YOLOv8 ONNX performance across different input sizes and thread counts on Raspberry Pi.
Helps select the optimal resolution and thread count for best FPS without losing detection accuracy.
"""

import argparse
import os
import time
import cv2
import numpy as np


def run_benchmark(model_path: str, input_size=(640, 640), num_threads=4, iterations=30):
    if not os.path.exists(model_path):
        print(f"Error: Model not found at {model_path}")
        return None

    cv2.setNumThreads(num_threads)
    net = cv2.dnn.readNetFromONNX(model_path)
    net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
    net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)

    in_w, in_h = input_size
    dummy_frame = np.random.randint(0, 255, (360, 640, 3), dtype=np.uint8)

    # Warmup runs
    for _ in range(3):
        blob = cv2.dnn.blobFromImage(dummy_frame, 1.0 / 255.0, (in_w, in_h), swapRB=True, crop=False)
        net.setInput(blob)
        _ = net.forward()

    times = []
    for _ in range(iterations):
        t0 = time.perf_counter()
        blob = cv2.dnn.blobFromImage(dummy_frame, 1.0 / 255.0, (in_w, in_h), swapRB=True, crop=False)
        net.setInput(blob)
        _ = net.forward()
        t1 = time.perf_counter()
        times.append((t1 - t0) * 1000.0)

    avg_ms = np.mean(times)
    min_ms = np.min(times)
    max_ms = np.max(times)
    fps = 1000.0 / avg_ms

    return {
        "input_size": f"{in_w}x{in_h}",
        "threads": num_threads,
        "avg_ms": avg_ms,
        "min_ms": min_ms,
        "max_ms": max_ms,
        "fps": fps
    }


def main():
    parser = argparse.ArgumentParser(description="Benchmark YOLOv8 ONNX on Raspberry Pi")
    parser.add_argument("--model", type=str, default="ai/models/yolov8n.onnx", help="Path to ONNX model")
    parser.add_argument("--iterations", type=int, default=20, help="Number of benchmark iterations")
    args = parser.parse_args()

    # Search paths if not found directly
    model_path = args.model
    if not os.path.exists(model_path):
        candidates = [
            "ai/models/yolov8n.onnx",
            "/home/cinemaguardai/CinemaGuardAI/ai/models/yolov8n.onnx",
            "yolov8n.onnx"
        ]
        for c in candidates:
            if os.path.exists(c):
                model_path = c
                break

    print("=" * 65)
    print("       CINEMAGUARD AI — RASPBERRY PI 4 INFERENCE BENCHMARK")
    print("=" * 65)
    print(f"Model: {model_path}")
    print(f"Iterations per config: {args.iterations}")
    print("-" * 65)
    print(f"{'Resolution':<12} | {'Threads':<8} | {'Avg Latency':<12} | {'FPS':<10}")
    print("-" * 65)

    test_configs = [
        ((640, 640), 4),
        ((640, 640), 2),
        ((416, 416), 4),
        ((320, 320), 4),
        ((320, 320), 2),
    ]

    results = []
    for (res, threads) in test_configs:
        try:
            res_dict = run_benchmark(model_path, input_size=res, num_threads=threads, iterations=args.iterations)
            if res_dict:
                results.append(res_dict)
                print(f"{res_dict['input_size']:<12} | {res_dict['threads']:<8} | {res_dict['avg_ms']:>7.1f} ms   | {res_dict['fps']:>6.2f} FPS")
        except Exception as e:
            print(f"{res[0]}x{res[1]} (threads={threads}): FAILED ({e})")

    print("=" * 65)
    if results:
        fastest = max(results, key=lambda x: x["fps"])
        print(f"Recommendation: For highest FPS, use {fastest['input_size']} with {fastest['threads']} threads ({fastest['fps']:.2f} FPS).")
    print("=" * 65)


if __name__ == "__main__":
    main()
