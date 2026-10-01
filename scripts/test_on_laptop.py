#!/usr/bin/env python3
"""
CinemaGuard AI — Real-Time Laptop Webcam Testing Suite
Tests the fine-tuned 'cinemaguard_best.onnx' model directly on your Mac.
Opens your laptop webcam (1080p FaceTime camera) and serves a live preview
at http://localhost:5000 with real-time phone detection bounding boxes.
"""

import os
import sys
import time
import cv2
import numpy as np
from flask import Flask, Response, render_template_string

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PROJECT_ROOT, "CinemaGuardAI"))

from ai.yolo_detector import YOLODetector
from ai.phone_matcher import PhoneMatcher

app = Flask(__name__)

# Initialize model
MODEL_PATH = os.path.join(PROJECT_ROOT, "CinemaGuardAI", "ai", "models", "cinemaguard_best.onnx")
detector = YOLODetector(model_path=MODEL_PATH)
detector.target_conf_threshold = 0.35

print("=" * 65)
print("  CINEMAGUARD AI — LOCAL LAPTOP WEBCAM TEST")
print("=" * 65)
print(f"Loaded Model: {MODEL_PATH}")
print(f"Target Confidence Threshold: {detector.target_conf_threshold}")
print("Opening laptop webcam...")

cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

HTML_PAGE = """
<!DOCTYPE html>
<html>
<head>
  <title>CinemaGuard AI — Laptop Webcam Test</title>
  <style>
    body {
      background: #090d16;
      color: #e2e8f0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      margin: 0;
      padding: 24px;
      display: flex;
      flex-direction: column;
      align-items: center;
    }
    h1 {
      margin-bottom: 6px;
      color: #38bdf8;
      font-size: 26px;
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .badge {
      background: #0ea5e9;
      color: #fff;
      font-size: 12px;
      padding: 3px 8px;
      border-radius: 4px;
      font-weight: 700;
    }
    .feed-container {
      margin-top: 18px;
      border: 2px solid #1e293b;
      border-radius: 12px;
      overflow: hidden;
      box-shadow: 0 10px 30px rgba(0,0,0,0.6);
      background: #000;
      max-width: 960px;
      width: 100%;
    }
    img {
      width: 100%;
      height: auto;
      display: block;
    }
    .status-bar {
      margin-top: 14px;
      background: #111827;
      padding: 12px 20px;
      border-radius: 8px;
      border: 1px solid #1f2937;
      font-family: monospace;
      color: #10b981;
      font-size: 14px;
      max-width: 920px;
      width: 100%;
      box-sizing: border-box;
      display: flex;
      justify-content: space-between;
    }
    .instruction {
      margin-top: 16px;
      color: #94a3b8;
      font-size: 14px;
      text-align: center;
    }
  </style>
</head>
<body>
  <h1>
    <span>CINEMAGUARD AI</span>
    <span class="badge">LAPTOP WEBCAM LIVE TEST</span>
  </h1>
  <p class="instruction">
    Hold your smartphone in front of your laptop camera (front, back, or side view) to test real-time detection.
  </p>
  <div class="feed-container">
    <img src="/video_feed" alt="Laptop Webcam Feed">
  </div>
  <div class="status-bar">
    <span>Active Model: <strong>cinemaguard_best.onnx (Fine-Tuned v2.0)</strong></span>
    <span>Target: <strong>mobile_phone</strong></span>
  </div>
</body>
</html>
"""


def generate_frames():
    fps_time = time.time()
    fps = 0.0

    while True:
        success, frame = cap.read()
        if not success:
            time.sleep(0.03)
            continue

        # Resize to standard surveillance test resolution
        frame = cv2.resize(frame, (960, 540))
        h, w = frame.shape[:2]

        t0 = time.time()
        dets = detector.infer(frame, frame_id=1, timestamp=t0)
        dt = (time.time() - t0) * 1000.0

        # Draw verified phone detections
        for det in dets:
            x1, y1, x2, y2 = det.bbox
            conf = det.confidence
            cname = det.class_name.upper().replace("_", " ")

            # Neon amber/cyan box for phone
            box_color = (0, 230, 255)
            cv2.rectangle(frame, (x1, y1), (x2, y2), box_color, 3)

            # Corner accents
            corner = 16
            cv2.line(frame, (x1, y1), (x1 + corner, y1), (0, 255, 255), 4)
            cv2.line(frame, (x1, y1), (x1, y1 + corner), (0, 255, 255), 4)
            cv2.line(frame, (x2, y1), (x2 - corner, y1), (0, 255, 255), 4)
            cv2.line(frame, (x2, y1), (x2, y1 + corner), (0, 255, 255), 4)
            cv2.line(frame, (x1, y2), (x1 + corner, y2), (0, 255, 255), 4)
            cv2.line(frame, (x1, y2), (x1, y2 - corner), (0, 255, 255), 4)
            cv2.line(frame, (x2, y2), (x2 - corner, y2), (0, 255, 255), 4)
            cv2.line(frame, (x2, y2), (x2, y2 - corner), (0, 255, 255), 4)

            label = f"{cname}: {conf * 100:.1f}%"
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
            cv2.rectangle(frame, (x1, max(0, y1 - th - 12)), (x1 + tw + 14, y1), (0, 160, 210), -1)
            cv2.putText(frame, label, (x1 + 6, y1 - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 2)

        # Performance overlay
        now = time.time()
        fps = 0.9 * fps + 0.1 * (1.0 / max(0.001, now - fps_time))
        fps_time = now

        info = f"FPS: {fps:.1f} | Latency: {dt:.1f}ms | Detected: {len(dets)}"
        cv2.putText(frame, info, (16, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 128), 2)

        ret, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not ret:
            continue

        yield (b"--frame\r\n"
               b"Content-Type: image/jpeg\r\n\r\n" + buffer.tobytes() + b"\r\n")


@app.route("/")
def index():
    return render_template_string(HTML_PAGE)


@app.route("/video_feed")
def video_feed():
    return Response(generate_frames(), mimetype="multipart/x-mixed-replace; boundary=frame")


if __name__ == "__main__":
    print("\n" + "=" * 65)
    print("  LIVE WEBCAM TESTING SERVER READY!")
    print("  Open your browser at: http://localhost:5001")
    print("=" * 65 + "\n")
    app.run(host="0.0.0.0", port=5001, debug=False, threaded=True)
