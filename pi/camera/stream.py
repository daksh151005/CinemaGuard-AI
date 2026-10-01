"""
CinemaGuard AI — Unified Camera, AI & Streaming Server
Runs as a SINGLE process owning the camera, avoiding hardware resource conflicts.

Architecture:
- Camera Capture Thread: Reads frames from Picamera2 (IMX708 NoIR) at ~25-30 FPS.
- AI Worker Thread: Asynchronously runs OpenCV DNN YOLOv8n ONNX inference + NMS without stalling video.
- Seat Mapper: Maps device detection coordinates to auditorium seat polygons.
- Evidence Manager: Automatically saves snapshots and JSON logs on confirmed alerts.
- ESP32 Serial Bridge: Triggers Red LED, Buzzer, and OLED/TFT updates on alert.
- Flask Web Server: Serves live MJPEG stream and telemetry to Mac/PC browser at :8080.
"""

import argparse
import datetime
import logging
import os
import sys
import threading
import time
from typing import Dict, List, Optional, Tuple

import cv2
from flask import Flask, Response, jsonify, render_template, request, send_from_directory
import numpy as np

# Adjust sys.path to allow imports from pi root
PI_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PI_ROOT not in sys.path:
    sys.path.insert(0, PI_ROOT)

from ai.detector import YOLODetector
from alerts.esp32_serial import ESP32Bridge
from alerts.whatsapp import WhatsAppAlertService
from evidence.evidence_manager import EvidenceManager
from seats.seat_mapper import SeatMapper

# Logging configuration
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("cinemaguard.stream")

# Flask app setup
template_dir = os.path.join(PI_ROOT, "dashboard", "templates")
app = Flask(__name__, template_folder=template_dir)


class CinemaGuardPipeline:
    """Unified single-process pipeline managing Picamera2, AI worker, and hardware dispatch."""

    def __init__(
        self,
        model_path: Optional[str] = None,
        seat_config_path: Optional[str] = None,
        evidence_dir: Optional[str] = None,
        camera_resolution: Tuple[int, int] = (640, 360),
        yolo_input_size: Tuple[int, int] = (320, 320),
        target_fps: int = 30,
        enable_seat_overlay: bool = True
    ):
        self.camera_resolution = camera_resolution
        self.yolo_input_size = yolo_input_size
        self.target_fps = target_fps
        self.enable_seat_overlay = enable_seat_overlay

        # Submodules
        self.detector = YOLODetector(
            model_path=model_path,
            input_size=yolo_input_size,
            conf_threshold=0.55,
            target_conf_threshold=0.52,
            nms_threshold=0.45,
            target_classes=["cell phone"],
            temporal_window=5,
            temporal_min_hits=3,
            enhance_low_light=True
        )
        self.seat_mapper = SeatMapper(seat_config_path)
        self.evidence_mgr = EvidenceManager(evidence_dir=evidence_dir, cooldown_seconds=4.0)
        self.esp32 = ESP32Bridge()
        self.whatsapp = WhatsAppAlertService()

        # Continuous recording dwell tracking (10.0 seconds verification)
        self.dwell_required_seconds = 10.0
        self.seat_dwell_trackers: Dict[str, Dict] = {}

        # Shared state & synchronization
        self._lock = threading.Lock()
        self.running = False
        self.raw_frame: Optional[np.ndarray] = None
        self.annotated_frame: Optional[np.ndarray] = None

        self.latest_detections: List[Dict] = []
        self.active_seat: str = "UNKNOWN"
        self.active_device: Optional[str] = None
        self.alert_active: bool = False
        self.alert_history: List[Dict] = []

        # Performance metrics
        self.stream_fps = 0.0
        self.ai_fps = 0.0
        self._frame_count = 0
        self._fps_start_time = time.time()
        self._ai_frame_count = 0
        self._ai_fps_start_time = time.time()

        # Camera instance (Picamera2, OpenCV, or Synthetic fallback)
        self.picam2 = None
        self.cv_cap = None
        self.is_picamera2 = False
        self.is_synthetic = False
        self._synthetic_tick = 0

    def init_camera(self) -> bool:
        """Initializes Picamera2 on Raspberry Pi, or falls back to cv2.VideoCapture / Synthetic feed."""
        cam_w, cam_h = self.camera_resolution

        # 1. Attempt Picamera2 initialization
        try:
            from picamera2 import Picamera2
            logger.info("Attempting to initialize Picamera2 (IMX708 NoIR)...")
            self.picam2 = Picamera2()
            config = self.picam2.create_preview_configuration(
                main={"size": (cam_w, cam_h), "format": "BGR888"}
            )
            self.picam2.configure(config)
            self.picam2.start()
            self.is_picamera2 = True
            time.sleep(1.0)  # Allow AGC/AEC to converge
            logger.info(f"Picamera2 started successfully at {cam_w}x{cam_h} (BGR888 preview mode)")
            return True
        except (ImportError, Exception) as e:
            logger.warning(f"Picamera2 unavailable: {e}")
            logger.warning("If camera was working before, check:")
            logger.warning("  1) Is another process holding the camera? Run: sudo pkill -9 -f 'python3|rpicam'")
            logger.warning("  2) Test camera connection: rpicam-hello --list-cameras")
            logger.warning("  3) Check ribbon cable: ensure silver contacts face HDMI ports")
            self.is_picamera2 = False

        # 2. Fallback to OpenCV VideoCapture (for USB webcam or V4L2)
        try:
            self.cv_cap = cv2.VideoCapture(0)
            if self.cv_cap.isOpened():
                self.cv_cap.set(cv2.CAP_PROP_FRAME_WIDTH, cam_w)
                self.cv_cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cam_h)
                ret, test_frame = self.cv_cap.read()
                if ret and test_frame is not None:
                    logger.info("OpenCV VideoCapture(0) opened successfully.")
                    return True
                else:
                    self.cv_cap.release()
                    self.cv_cap = None
        except Exception as e:
            logger.error(f"OpenCV VideoCapture failed: {e}")

        # 3. Graceful Fallback: Synthetic Cinema Simulation Feed
        logger.warning("=" * 65)
        logger.warning("  NO PHYSICAL CAMERA DETECTED — RUNNING IN TEST / SIMULATION MODE")
        logger.warning("  The web dashboard will start so you can test AI, seats & alerts.")
        logger.warning("=" * 65)
        self.is_synthetic = True
        return True

    def _generate_synthetic_frame(self) -> np.ndarray:
        """Generates a simulated cinema auditorium frame for offline testing."""
        w, h = self.camera_resolution
        frame = np.zeros((h, w, 3), dtype=np.uint8)
        # Deep cinema dark blue background
        frame[:] = (20, 15, 10)

        # Draw simulated cinema screen at top
        cv2.rectangle(frame, (int(w * 0.15), 10), (int(w * 0.85), 35), (200, 200, 210), -1)
        cv2.putText(frame, "MOVIE SCREEN", (int(w * 0.38), 26), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (10, 10, 10), 1, cv2.LINE_AA)

        # Draw seats grid outlines
        for r, row_y in enumerate([0.31, 0.57, 0.83]):
            for c, col_x in enumerate([0.15, 0.38, 0.62, 0.85]):
                sx, sy = int(col_x * w), int(row_y * h)
                cv2.circle(frame, (sx, sy), 22, (50, 40, 30), -1)
                cv2.circle(frame, (sx, sy), 22, (80, 70, 50), 1)

        # Offline / simulation watermark
        self._synthetic_tick += 1
        cv2.putText(frame, "[SIMULATION MODE - NO CAMERA DETECTED]", (int(w * 0.18), h - 15),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 165, 255), 1, cv2.LINE_AA)
        return frame

    def capture_loop(self) -> None:
        """Dedicated thread continuously reading frames at 25-30 FPS."""
        logger.info("Camera capture thread started.")
        while self.running:
            frame = None
            if self.is_picamera2 and self.picam2:
                try:
                    frame = self.picam2.capture_array()
                except Exception as e:
                    logger.error(f"Picamera2 capture error: {e}")
                    time.sleep(0.05)
            elif self.cv_cap and self.cv_cap.isOpened():
                ret, frame = self.cv_cap.read()
                if not ret:
                    time.sleep(0.05)
                    continue
            elif self.is_synthetic:
                frame = self._generate_synthetic_frame()

            if frame is not None:
                with self._lock:
                    self.raw_frame = frame
                    self._frame_count += 1
                    elapsed = time.time() - self._fps_start_time
                    if elapsed >= 1.0:
                        self.stream_fps = self._frame_count / elapsed
                        self._frame_count = 0
                        self._fps_start_time = time.time()

            # Slight sleep to pace around target_fps
            time.sleep(1.0 / (self.target_fps * 1.5))

    def ai_worker_loop(self) -> None:
        """Dedicated worker thread running YOLOv8 ONNX inference asynchronously."""
        logger.info("AI inference worker thread started.")
        while self.running:
            target_frame = None
            with self._lock:
                if self.raw_frame is not None:
                    target_frame = self.raw_frame.copy()

            if target_frame is None:
                time.sleep(0.02)
                continue

            h, w = target_frame.shape[:2]
            detections = self.detector.detect(target_frame)

            detected_seat = "UNKNOWN"
            detected_device = None
            detected_conf = 0.0
            has_confirmed_threat = False
            now = time.time()

            for det in detections:
                if det["is_target"]:
                    seat = self.seat_mapper.map_box_to_seat(det["box"], w, h)
                    det["seat"] = seat

                    # Track continuous presence at this seat
                    tracker = self.seat_dwell_trackers.get(seat)
                    if tracker is None:
                        tracker = {
                            "first_seen": now,
                            "last_seen": now,
                            "triggered": False,
                            "confidence": det["confidence"],
                            "device": det["class_name"]
                        }
                        self.seat_dwell_trackers[seat] = tracker
                    else:
                        tracker["last_seen"] = now
                        tracker["confidence"] = max(tracker["confidence"], det["confidence"])
                        tracker["device"] = det["class_name"]

                    dwell_duration = now - tracker["first_seen"]
                    det["dwell_time"] = round(dwell_duration, 1)
                    det["dwell_required"] = self.dwell_required_seconds
                    det["is_piracy_confirmed"] = (dwell_duration >= self.dwell_required_seconds)

                    # Trigger alert only when phone is held continuously for 10.0+ seconds
                    if det["is_piracy_confirmed"] and not tracker["triggered"]:
                        tracker["triggered"] = True
                        has_confirmed_threat = True
                        detected_seat = seat
                        detected_device = tracker["device"]
                        detected_conf = tracker["confidence"]
                        logger.warning(
                            f"🚨 CONTINUOUS RECORDING CONFIRMED: Phone held for {dwell_duration:.1f}s at Seat {seat}!"
                        )
                else:
                    det["dwell_time"] = 0.0
                    det["dwell_required"] = self.dwell_required_seconds
                    det["is_piracy_confirmed"] = False

            # Reset seats where phone is no longer detected (after 2.0s absence)
            stale_seats = [
                s for s, trk in self.seat_dwell_trackers.items()
                if (now - trk["last_seen"]) > 2.0
            ]
            for s in stale_seats:
                logger.info(f"Phone removed from Seat {s}. Resetting dwell tracker.")
                del self.seat_dwell_trackers[s]

            # Handle alert trigger
            if has_confirmed_threat:
                with self._lock:
                    self.alert_active = True
                    self.active_seat = detected_seat
                    self.active_device = detected_device

                # Evidence capture
                saved_meta = self.evidence_mgr.capture_evidence(
                    frame=target_frame,
                    seat=detected_seat,
                    device=detected_device,
                    confidence=detected_conf,
                    box=detections[0]["box"]
                )
                if saved_meta:
                    with self._lock:
                        self.alert_history.insert(0, saved_meta)
                        if len(self.alert_history) > 50:
                            self.alert_history.pop()

                # Dispatch alert to ESP32 hardware
                self.esp32.send_alert(detected_seat, detected_device, detected_conf)

                # Dispatch real-time WhatsApp alert
                self.whatsapp.send_alert_async(detected_seat, detected_device, detected_conf)

            # Update shared detections
            with self._lock:
                self.latest_detections = detections
                if not has_confirmed_threat and not self.alert_active:
                    self.active_seat = "UNKNOWN"
                self._ai_frame_count += 1
                ai_elapsed = time.time() - self._ai_fps_start_time
                if ai_elapsed >= 1.0:
                    self.ai_fps = self._ai_frame_count / ai_elapsed
                    self._ai_frame_count = 0
                    self._ai_fps_start_time = time.time()

            # Slight yield to avoid CPU starvation
            time.sleep(0.01)

    def draw_annotations(self, frame: np.ndarray) -> np.ndarray:
        """Overlays seat polygons, detection boxes, labels, and telemetry banner."""
        h, w = frame.shape[:2]

        with self._lock:
            detections = list(self.latest_detections)
            active_seat = self.active_seat if self.alert_active else None
            is_alert = self.alert_active
            s_fps = self.stream_fps
            ai_fps = self.ai_fps
            dev_name = self.active_device

        # 1. Draw seat polygon layout
        if self.enable_seat_overlay:
            frame = self.seat_mapper.draw_seat_overlay(frame, active_seat=active_seat, alpha=0.22)

        # 2. Draw detection bounding boxes
        for det in detections:
            x1, y1, x2, y2 = det["box"]
            is_target = det["is_target"]
            is_piracy = det.get("is_piracy_confirmed", False)
            dwell_time = det.get("dwell_time", 0.0)
            seat = det.get("seat", "")

            if is_piracy:
                color = (0, 0, 255)       # Red for confirmed recording piracy (10s+)
                thickness = 2
                tag = f"🚨 PIRACY: {det['class_name'].upper()} [{seat}] ({dwell_time:.1f}s)"
            elif is_target and dwell_time > 0:
                color = (0, 165, 255)     # Amber for candidate verifying (0-10s)
                thickness = 2
                tag = f"📱 DETECTED: [{seat}] {dwell_time:.1f}s/10s"
            else:
                color = (200, 200, 200)   # Grey for other objects
                thickness = 1
                tag = f"{det['class_name']} {det['confidence']*100:.0f}%"

            cv2.rectangle(frame, (x1, y1), (x2, y2), color, thickness)

            # Draw 10s progress bar underneath bounding box
            if is_target and not is_piracy and dwell_time > 0:
                progress = min(1.0, dwell_time / self.dwell_required_seconds)
                bar_w = int((x2 - x1) * progress)
                cv2.rectangle(frame, (x1, y2 + 2), (x2, y2 + 7), (40, 40, 40), -1)
                cv2.rectangle(frame, (x1, y2 + 2), (x1 + bar_w, y2 + 7), (0, 165, 255), -1)

            # Label banner
            (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
            cv2.rectangle(frame, (x1, max(0, y1 - th - 6)), (x1 + tw + 4, y1), color, -1)
            cv2.putText(
                frame, tag, (x1 + 2, max(th + 2, y1 - 4)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0) if is_piracy or is_target else (255, 255, 255), 1, cv2.LINE_AA
            )

        # 3. Top Telemetry Status HUD Bar
        hud_bg = frame[:28, :].copy()
        cv2.rectangle(frame, (0, 0), (w, 28), (15, 20, 30), -1)
        cv2.addWeighted(hud_bg, 0.2, frame[:28, :], 0.8, 0, frame[:28, :])

        # Status text
        status_text = "MONITORING" if not is_alert else f"ALERT: {dev_name or 'DEVICE'} [SEAT: {active_seat}]"
        status_color = (80, 220, 100) if not is_alert else (50, 50, 255)

        hud_left = f"CINEMAGUARD AI  |  STATE: {status_text}"
        hud_right = f"CAM: {s_fps:.1f} FPS | AI: {ai_fps:.1f} FPS"

        cv2.putText(frame, hud_left, (10, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.45, status_color, 1, cv2.LINE_AA)
        (rw, _), _ = cv2.getTextSize(hud_right, cv2.FONT_HERSHEY_SIMPLEX, 0.40, 1)
        cv2.putText(frame, hud_right, (w - rw - 10, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.40, (180, 190, 200), 1, cv2.LINE_AA)

        return frame

    def start(self) -> bool:
        """Starts camera hardware and background worker threads."""
        if not self.init_camera():
            return False

        self.running = True
        self.cam_thread = threading.Thread(target=self.capture_loop, daemon=True, name="CamCapture")
        self.ai_thread = threading.Thread(target=self.ai_worker_loop, daemon=True, name="AIWorker")

        self.cam_thread.start()
        self.ai_thread.start()
        logger.info("CinemaGuard AI Pipeline running.")
        return True

    def reset_alert(self) -> None:
        """Clears active alert status and returns ESP32 to green READY state."""
        with self._lock:
            self.alert_active = False
            self.active_seat = "UNKNOWN"
            self.active_device = None
            self.detector.history.clear()
            self.seat_dwell_trackers.clear()
        self.esp32.send_reset()
        logger.info("Alert state manually reset (dwell trackers cleared).")

    def simulate_test_alert(self, seat: str = "A3", device: str = "cell phone") -> Dict:
        """Simulates an alert for end-to-end verification."""
        with self._lock:
            self.alert_active = True
            self.active_seat = seat
            self.active_device = device
            target_frame = self.raw_frame.copy() if self.raw_frame is not None else np.zeros((360, 640, 3), dtype=np.uint8)

        meta = self.evidence_mgr.capture_evidence(
            frame=target_frame,
            seat=seat,
            device=device,
            confidence=0.89,
            box=(280, 120, 360, 240)
        )
        if meta:
            with self._lock:
                self.alert_history.insert(0, meta)

        self.esp32.send_alert(seat, device, 0.89)
        self.whatsapp.send_alert_async(seat, device, 0.89)
        return meta or {}

    def stop(self) -> None:
        """Gracefully releases camera and hardware resources."""
        self.running = False
        if self.picam2:
            try:
                self.picam2.stop()
                self.picam2.close()
            except Exception:
                pass
        if self.cv_cap:
            try:
                self.cv_cap.release()
            except Exception:
                pass
        self.esp32.close()
        logger.info("CinemaGuard pipeline stopped.")


# Global pipeline instance
pipeline: Optional[CinemaGuardPipeline] = None


def generate_frames():
    """MJPEG stream frame generator."""
    while pipeline and pipeline.running:
        with pipeline._lock:
            frame = pipeline.raw_frame.copy() if pipeline.raw_frame is not None else None

        if frame is None:
            time.sleep(0.03)
            continue

        annotated = pipeline.draw_annotations(frame)
        ret, buffer = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        if not ret:
            continue

        frame_bytes = buffer.tobytes()
        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n"
        )
        # Yield to match ~25-30 FPS
        time.sleep(0.033)


# --- Flask Web Endpoints ---

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/video_feed")
def video_feed():
    return Response(generate_frames(), mimetype="multipart/x-mixed-replace; boundary=frame")


@app.route("/api/status")
def api_status():
    if not pipeline:
        return jsonify({"system_status": "OFFLINE"}), 503
    with pipeline._lock:
        return jsonify({
            "system_status": "ONLINE",
            "alert_active": pipeline.alert_active,
            "active_seat": pipeline.active_seat,
            "active_device": pipeline.active_device,
            "stream_fps": round(pipeline.stream_fps, 1),
            "ai_fps": round(pipeline.ai_fps, 1),
            "esp32_connected": pipeline.esp32.is_connected
        })


@app.route("/api/alerts")
def api_alerts():
    if not pipeline:
        return jsonify([])
    with pipeline._lock:
        return jsonify(list(pipeline.alert_history))


@app.route("/api/evidence")
def api_evidence():
    if not pipeline:
        return jsonify([])
    return jsonify(pipeline.evidence_mgr.get_recent_evidence(limit=20))


@app.route("/evidence/<path:filename>")
def serve_evidence(filename):
    if not pipeline:
        return "", 404
    return send_from_directory(pipeline.evidence_mgr.evidence_dir, filename)


@app.route("/api/reset", methods=["POST"])
def api_reset():
    if pipeline:
        pipeline.reset_alert()
    return jsonify({"status": "RESET_OK"})


@app.route("/api/test_alert", methods=["POST"])
def api_test_alert():
    if pipeline:
        meta = pipeline.simulate_test_alert()
        return jsonify({"status": "ALERT_TRIGGERED", "event": meta})
    return jsonify({"status": "ERROR"}), 500


@app.route("/api/whatsapp/config", methods=["GET", "POST"])
def api_whatsapp_config():
    if not pipeline:
        return jsonify({"status": "ERROR"}), 503
    if request.method == "POST":
        data = request.get_json() or {}
        # If auth_token or api_key contains masked stars, preserve existing secret
        tw_in = data.get("twilio", {})
        if tw_in and "****" in tw_in.get("auth_token", ""):
            tw_in["auth_token"] = pipeline.whatsapp.config.get("twilio", {}).get("auth_token", "")
        if "****" in data.get("api_key", ""):
            data["api_key"] = pipeline.whatsapp.config.get("api_key", "")
        pipeline.whatsapp.save_config(data)
        return jsonify({"status": "UPDATED", "config": pipeline.whatsapp.config})
    # GET: Return config with masked secrets
    cfg = dict(pipeline.whatsapp.config)
    k = cfg.get("api_key", "")
    if len(k) > 4:
        cfg["api_key"] = k[:2] + "****" + k[-2:]
    tw = dict(cfg.get("twilio", {}))
    t = tw.get("auth_token", "")
    if len(t) > 4:
        tw["auth_token"] = t[:2] + "****" + t[-2:]
    cfg["twilio"] = tw
    return jsonify(cfg)


@app.route("/api/whatsapp/test", methods=["POST"])
def api_whatsapp_test():
    if not pipeline:
        return jsonify({"status": "ERROR"}), 503
    ok = pipeline.whatsapp.send_alert_async("A3", "CELL PHONE (TEST)", 0.95)
    return jsonify({"status": "DISPATCHED" if ok else "COOLDOWN_ACTIVE"})


def main():
    global pipeline
    parser = argparse.ArgumentParser(description="CinemaGuard AI Unified Stream Server")
    parser.add_argument("--host", type=str, default="0.0.0.0", help="Flask host interface")
    parser.add_argument("--port", type=int, default=8080, help="Flask port (default: 8080)")
    parser.add_argument("--model", type=str, default=None, help="Path to YOLOv8 ONNX model")
    parser.add_argument("--yolo-size", type=int, default=320, help="YOLO input square dimension (default: 320)")
    args = parser.parse_args()

    pipeline = CinemaGuardPipeline(
        model_path=args.model,
        yolo_input_size=(args.yolo_size, args.yolo_size)
    )

    if not pipeline.start():
        logger.error("Failed to start CinemaGuard Pipeline. Exiting.")
        sys.exit(1)

    try:
        logger.info(f"Starting CinemaGuard AI Web Dashboard on http://{args.host}:{args.port}")
        app.run(host=args.host, port=args.port, threaded=True, debug=False)
    except KeyboardInterrupt:
        logger.info("Shutdown requested.")
    finally:
        pipeline.stop()


if __name__ == "__main__":
    main()
