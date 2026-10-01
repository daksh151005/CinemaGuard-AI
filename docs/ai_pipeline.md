# CinemaGuard AI — AI Inference & Temporal Tracking Pipeline

## 1. Zero PyTorch Overhead
To achieve reliable real-time performance on a Raspberry Pi 4 CPU without thermal throttling, CinemaGuard AI does NOT load PyTorch or TorchVision at runtime.
All models are executed using OpenCV DNN's optimized C++ engine with multi-threading (4 threads matching the 4 Cortex-A72 cores).

## 2. Low-Light CLAHE Enhancement
In pitch-black theatre auditoriums:
1. Frame is converted from BGR to LAB color space.
2. The luminance (L) channel is enhanced via Contrast Limited Adaptive Histogram Equalization (`clipLimit=2.0`, `tileGridSize=(8, 8)`).
3. The image is converted back to BGR before YOLO letterboxing. This brings out glowing phone screens and device chassis hidden in dark seats.

## 3. Temporal Confirmation Window (Anti-Spam / Anti-False-Alarm)
A single noisy detection never triggers an alarm:
- Each detected object is tracked across consecutive frames using Spatial Intersection-over-Union (`IoU >= 0.35`).
- The system requires $K$-of-$N$ confirmations (e.g. 3 detections within a 2.0-second sliding window).
- Once confirmed, the event is registered and a cooldown timer (e.g. 5.0 seconds per seat) prevents duplicate alert storms.
