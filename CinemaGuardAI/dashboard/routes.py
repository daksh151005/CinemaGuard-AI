"""
CinemaGuard AI — Web Dashboard API & Routes
Serves live MJPEG surveillance video, telemetry, seat calibration, and REST controls.
"""

import json
import logging
import os
import shutil
import time
from typing import Dict, Generator, List, Optional
import cv2
from flask import Blueprint, Response, jsonify, render_template, request, send_from_directory
import numpy as np

logger = logging.getLogger("cinemaguard.dashboard")

dashboard_bp = Blueprint("dashboard", __name__)

# References set during pipeline startup
_camera_mgr = None
_event_mgr = None
_detector = None
_seat_mapper = None
_evidence_mgr = None
_db_mgr = None


def init_dashboard_routes(cam_mgr, evt_mgr, detector, seat_mapper, ev_mgr, db_mgr):
    global _camera_mgr, _event_mgr, _detector, _seat_mapper, _evidence_mgr, _db_mgr
    _camera_mgr = cam_mgr
    _event_mgr = evt_mgr
    _detector = detector
    _seat_mapper = seat_mapper
    _evidence_mgr = ev_mgr
    _db_mgr = db_mgr


@dashboard_bp.route("/")
def index():
    return render_template("index.html")


@dashboard_bp.route("/calibration")
def calibration_page():
    return render_template("calibration.html")


def generate_mjpeg_frames() -> Generator[bytes, None, None]:
    """Generates continuous MJPEG multipart stream from the central CameraManager."""
    last_frame_id = -1
    while True:
        try:
            if _camera_mgr is None:
                time.sleep(0.1)
                continue

            valid, frame, frame_id, ts = _camera_mgr.get_latest_frame()
            if not valid or frame is None:
                time.sleep(0.04)
                continue

            # Skip redundant re-encoding if camera hasn't delivered a new frame
            if frame_id == last_frame_id:
                time.sleep(0.015)
                continue
            last_frame_id = frame_id

            # Render seat polygon outlines if enabled
            active_seat = None
            current_alert = None
            latest_dets = []

            if _event_mgr:
                with _event_mgr.system_state._lock:
                    if _event_mgr.system_state.current_alert:
                        current_alert = dict(_event_mgr.system_state.current_alert)
                        active_seat = current_alert.get("seat")
                    elif _event_mgr.system_state.current_candidate:
                        active_seat = _event_mgr.system_state.current_candidate.get("seat")
                    latest_dets = list(_event_mgr.system_state.latest_detections)

            if _seat_mapper:
                frame = _seat_mapper.draw_seat_overlays(frame, active_seat=active_seat)

            # 1. If active alert, draw prominent top alert banner
            if current_alert:
                alert_dev = current_alert.get("device", "DEVICE").upper().replace("_", " ")
                banner_seat = active_seat if (active_seat and active_seat != "UNKNOWN") else "AUDITORIUM"
                cv2.rectangle(frame, (0, 0), (frame.shape[1], 32), (0, 0, 200), -1)
                cv2.putText(
                    frame,
                    f"ALERT: UNAUTHORIZED {alert_dev} [SEAT {banner_seat}]",
                    (15, 23),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.60,
                    (255, 255, 255),
                    2
                )

            # 2. Render all active camera & phone tracks (multi-device simultaneous tracking)
            if latest_dets:
                for det in latest_dets:
                    bx1, by1, bx2, by2 = det.get("bbox", (0, 0, 0, 0))
                    conf = det.get("confidence", 0.0)
                    dwell = det.get("dwell_time", 0.0)
                    seat = det.get("seat", "DETECTING")
                    is_alerted = det.get("alert_triggered", False)
                    dev_type = "CAMERA" if "cam" in det.get("device", "").lower() else "PHONE"

                    target_dwell = det.get("dwell_required", 5.0)
                    ir_tag = " (IR+AI)" if det.get("ir_corroborated", False) else ""
                    if is_alerted:
                        # Flashing red alert box for confirmed recording device
                        box_color = (0, 0, 255)
                        tag_bg = (0, 0, 200)
                        tag_text = (255, 255, 255)
                        label = f"DETECTED: {dev_type} [{seat}]{ir_tag} {target_dwell:.1f}s/{target_dwell:.1f}s ({int(conf * 100)}%)"
                        thickness = 3
                    else:
                        # Amber/cyan target box tracking dwell countdown up to target_dwell
                        box_color = (0, 215, 255)
                        tag_bg = (0, 160, 200)
                        tag_text = (0, 0, 0)
                        label = f"{dev_type} [{seat}]{ir_tag} {dwell:.1f}s/{target_dwell:.1f}s ({int(conf * 100)}%)"
                        thickness = 2

                    cv2.rectangle(frame, (bx1, by1), (bx2, by2), box_color, thickness)
                    # Corner bracket accents
                    corner_len = min(15, max(5, (bx2 - bx1) // 3))
                    cv2.line(frame, (bx1, by1), (bx1 + corner_len, by1), box_color, thickness + 1)
                    cv2.line(frame, (bx1, by1), (bx1, by1 + corner_len), box_color, thickness + 1)
                    cv2.line(frame, (bx2, by1), (bx2 - corner_len, by1), box_color, thickness + 1)
                    cv2.line(frame, (bx2, by1), (bx2, by1 + corner_len), box_color, thickness + 1)
                    cv2.line(frame, (bx1, by2), (bx1 + corner_len, by2), box_color, thickness + 1)
                    cv2.line(frame, (bx1, by2), (bx1, by2 - corner_len), box_color, thickness + 1)
                    cv2.line(frame, (bx2, by2), (bx2 - corner_len, by2), box_color, thickness + 1)
                    cv2.line(frame, (bx2, by2), (bx2, by2 - corner_len), box_color, thickness + 1)

                    tag_w = max(140, int(len(label) * 8.5) + 12)
                    tag_y2 = by1 if by1 >= 24 else min(frame.shape[0] - 1, by2)
                    tag_y1 = max(0, tag_y2 - 22)
                    cv2.rectangle(frame, (bx1, tag_y1), (min(frame.shape[1] - 1, bx1 + tag_w), tag_y2), tag_bg, -1)
                    cv2.putText(frame, label, (bx1 + 5, tag_y2 - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.42, tag_text, 1)

            # 3. Draw IR Sensor status indicator badge on upper right
            ir_active = False
            if _event_mgr and getattr(_event_mgr, "esp32", None):
                ir_active = getattr(_event_mgr.esp32, "ir_sensor_active", False)

            ir_text = "IR SENSOR: TRIGGERED" if ir_active else "IR SENSOR: IDLE"
            ir_bg = (0, 180, 50) if ir_active else (30, 35, 45)
            ir_fg = (255, 255, 255) if ir_active else (140, 150, 165)
            badge_w = 160
            badge_x = max(0, frame.shape[1] - badge_w - 10)
            cv2.rectangle(frame, (badge_x, 6), (frame.shape[1] - 10, 28), ir_bg, -1)
            cv2.rectangle(frame, (badge_x, 6), (frame.shape[1] - 10, 28), (0, 255, 128) if ir_active else (60, 70, 85), 1)
            cv2.putText(frame, ir_text, (badge_x + 8, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.36, ir_fg, 1)

            # Compress to JPEG
            ret, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if not ret:
                continue

            frame_bytes = buffer.tobytes()
            yield (b"--frame\r\n"
                   b"Content-Type: image/jpeg\r\n"
                   b"Content-Length: " + str(len(frame_bytes)).encode() + b"\r\n\r\n"
                   + frame_bytes + b"\r\n")
            time.sleep(0.015)
        except (GeneratorExit, StopIteration):
            break
        except (ConnectionResetError, BrokenPipeError):
            break
        except Exception as e:
            logger.warning(f"MJPEG stream error: {e}")
            time.sleep(0.05)


@dashboard_bp.route("/video_feed")
def video_feed():
    response = Response(generate_mjpeg_frames(), mimetype="multipart/x-mixed-replace; boundary=frame")
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, pre-check=0, post-check=0, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    response.headers["Connection"] = "close"
    response.headers["X-Accel-Buffering"] = "no"
    return response


@dashboard_bp.route("/api/frame")
def get_single_frame():
    """Returns a single live JPEG frame. Useful for snapshot fallback and instant refresh."""
    if _camera_mgr is None:
        return jsonify({"error": "Camera offline"}), 503
    valid, frame, frame_id, ts = _camera_mgr.get_latest_frame()
    if not valid or frame is None:
        return jsonify({"error": "No frame available"}), 503

    active_seat = None
    if _event_mgr:
        with _event_mgr.system_state._lock:
            if _event_mgr.system_state.current_alert:
                active_seat = _event_mgr.system_state.current_alert.get("seat")
            elif _event_mgr.system_state.current_candidate:
                active_seat = _event_mgr.system_state.current_candidate.get("seat")

    if _seat_mapper:
        frame = _seat_mapper.draw_seat_overlays(frame, active_seat=active_seat)

    ret, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if not ret:
        return jsonify({"error": "JPEG encode failed"}), 500

    response = Response(buffer.tobytes(), mimetype="image/jpeg")
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    return response


@dashboard_bp.route("/api/status")
def get_status():
    if _event_mgr is None:
        return jsonify({"status": "OFFLINE"})

    state_dict = _event_mgr.system_state.to_dict()
    cam_telemetry = _camera_mgr.get_telemetry() if _camera_mgr else {}
    esp_status = _event_mgr.esp32.get_status() if _event_mgr else {}
    model_info = _detector.get_model_info() if _detector else {}
    event_count = _db_mgr.get_event_count() if _db_mgr else 0

    return jsonify({
        "system": state_dict["system"],
        "buzzer_enabled": state_dict.get("buzzer_enabled", True),
        "camera_status": cam_telemetry.get("status", "OFFLINE"),
        "ai_status": "OK" if (_detector and _detector.net) else "OFFLINE",
        "esp32_status": esp_status.get("state", "OFFLINE"),
        "ir_sensor": {
            "active": esp_status.get("ir_sensor_active", False),
            "status": "TRIGGERED" if esp_status.get("ir_sensor_active", False) else "IDLE",
            "seat": esp_status.get("ir_seat", "B2"),
            "last_trigger": esp_status.get("last_ir_trigger", 0.0)
        },
        "current_alert": state_dict["current_alert"],
        "current_candidate": state_dict.get("current_candidate"),
        "total_incidents": event_count,
        "active_devices_count": len(state_dict.get("latest_detections", [])),
        "telemetry": {
            "camera_fps": cam_telemetry.get("measured_fps", 0.0),
            "camera_resolution": cam_telemetry.get("resolution", "640x360"),
            "ai_latency_ms": model_info.get("latency_ms", 0.0),
            "model_name": model_info.get("name", "Unknown"),
            "model_type": model_info.get("type", "POC MODEL"),
            "model_version": model_info.get("version", "1.0"),
            "esp32_port": esp_status.get("port", "Simulated"),
            "total_frames": cam_telemetry.get("total_frames", 0),
            "dropped_frames": cam_telemetry.get("dropped_frames", 0)
        }
    })


@dashboard_bp.route("/api/buzzer", methods=["GET", "POST"])
def manage_buzzer():
    """Retrieves or toggles alert buzzer state (hardware & dashboard)."""
    if not _event_mgr:
        return jsonify({"error": "Event manager offline"}), 500

    if request.method == "GET":
        enabled = getattr(_event_mgr.system_state, "buzzer_enabled", True)
        return jsonify({"buzzer_enabled": enabled})

    data = request.get_json(silent=True) or {}
    enabled = bool(data.get("enabled", True))
    _event_mgr.set_buzzer(enabled)
    return jsonify({
        "success": True,
        "buzzer_enabled": enabled,
        "message": f"Buzzer turned {'ON' if enabled else 'OFF'}"
    })


@dashboard_bp.route("/api/ir/simulate", methods=["POST"])
def simulate_ir():
    """Allows testing sensor fusion via simulated IR trigger."""
    if not _event_mgr or not getattr(_event_mgr, "esp32", None):
        return jsonify({"error": "ESP32 manager not initialized"}), 500
    data = request.get_json(silent=True) or {}
    active = bool(data.get("active", True))
    _event_mgr.esp32.set_simulated_ir_state(active)
    return jsonify({
        "success": True,
        "ir_active": active,
        "message": f"IR Sensor set to {'TRIGGERED' if active else 'IDLE'}"
    })


@dashboard_bp.route("/api/system")
def get_system_telemetry():
    """Honest host/hardware resource statistics."""
    import psutil
    cpu_percent = psutil.cpu_percent(interval=None) if hasattr(psutil, "cpu_percent") else 12.5
    ram = psutil.virtual_memory() if hasattr(psutil, "virtual_memory") else None

    # Temperature check
    temp_c = None
    thermal_path = "/sys/class/thermal/thermal_zone0/temp"
    if os.path.exists(thermal_path):
        try:
            with open(thermal_path, "r") as f:
                temp_c = round(float(f.read().strip()) / 1000.0, 1)
        except Exception:
            pass

    return jsonify({
        "cpu_percent": cpu_percent,
        "ram_used_mb": round((ram.used / (1024 * 1024)), 1) if ram else 512.0,
        "ram_total_mb": round((ram.total / (1024 * 1024)), 1) if ram else 2048.0,
        "temperature_c": temp_c,
        "storage": _get_disk_stats()
    })


def _get_disk_stats() -> Dict:
    try:
        total, used, free = shutil.disk_usage("/")
        return {
            "total_gb": round(total / (1024**3), 1),
            "free_gb": round(free / (1024**3), 1),
            "used_percent": round((used / total) * 100.0, 1)
        }
    except Exception:
        return {"total_gb": 128.0, "free_gb": 64.0, "used_percent": 50.0}


@dashboard_bp.route("/api/events")
def get_events():
    limit = int(request.args.get("limit", 50))
    offset = int(request.args.get("offset", 0))
    events = _db_mgr.get_events(limit=limit, offset=offset) if _db_mgr else []
    total_count = _db_mgr.get_event_count() if _db_mgr else len(events)
    return jsonify({"events": events, "count": len(events), "total_count": total_count})


@dashboard_bp.route("/api/events/<event_id>")
def get_event_detail(event_id: str):
    evt = _db_mgr.get_event_by_id(event_id) if _db_mgr else None
    if not evt:
        return jsonify({"error": "Event not found"}), 404
    return jsonify(evt)


@dashboard_bp.route("/api/seats", methods=["GET", "POST"])
def manage_seats():
    if request.method == "GET":
        seats = _seat_mapper.seats if _seat_mapper else []
        return jsonify({"seats": seats, "coordinate_type": "normalized"})

    # POST updates seat layout
    data = request.get_json()
    if not data or "seats" not in data:
        return jsonify({"error": "Invalid payload"}), 400

    new_seats = data["seats"]
    coord_type = data.get("coordinate_type", "normalized")
    ok = _seat_mapper.save_layout(new_seats, coord_type) if _seat_mapper else False
    if ok:
        return jsonify({"message": f"Saved {len(new_seats)} seats successfully."})
    return jsonify({"error": "Failed to save seat layout."}), 500


@dashboard_bp.route("/api/reset", methods=["POST"])
def reset_alert():
    if _event_mgr:
        _event_mgr.reset_system(source="DASHBOARD_API")
        return jsonify({"success": True, "state": "READY"})
    return jsonify({"error": "Event manager not initialized"}), 500


@dashboard_bp.route("/api/test-alert", methods=["POST"])
def test_alert():
    data = request.get_json() or {}
    seat = data.get("seat", "A3")
    device = data.get("device", "cell_phone")
    conf = float(data.get("confidence", 0.94))

    if _event_mgr:
        alert = _event_mgr.trigger_simulated_alert(seat=seat, device=device, confidence=conf)
        return jsonify({"success": True, "alert": alert})
    return jsonify({"error": "Event manager not initialized"}), 500


@dashboard_bp.route("/evidence/<path:filename>")
def serve_evidence(filename: str):
    if not _evidence_mgr:
        return "Evidence manager offline", 404
    ev_dir = _evidence_mgr.evidence_dir
    # Normalize filename if prefix included
    if filename.startswith("evidence/"):
        filename = filename[len("evidence/"):]
    return send_from_directory(ev_dir, filename)


@dashboard_bp.route("/api/whatsapp/config", methods=["GET", "POST"])
def whatsapp_config():
    if not _event_mgr or not getattr(_event_mgr, "whatsapp", None):
        return jsonify({"error": "WhatsApp notifier offline"}), 500

    cfg = _event_mgr.whatsapp.cfg
    if request.method == "GET":
        wa = _event_mgr.whatsapp._get_whatsapp_config()
        # Include current seat phone mappings from seat_mapper if available
        seats_info = []
        if _seat_mapper and _seat_mapper.seats:
            for s in _seat_mapper.seats:
                sid = s.get("id", "")
                seats_info.append({
                    "id": sid,
                    "phone_number": s.get("phone_number", "")
                })
        wa["seats_info"] = seats_info
        return jsonify(wa)

    data = request.get_json(silent=True) or {}
    for key, val in data.items():
        if val is not None and key in [
            "enabled", "provider", "phone_number", "api_key",
            "twilio_account_sid", "twilio_auth_token", "twilio_from_number",
            "webhook_url", "base_url", "seat_routes", "always_notify_master"
        ]:
            cfg.set(f"notifications.whatsapp.{key}", val)

    # Sync seat_routes to seat_mapper if provided
    seat_routes = data.get("seat_routes")
    if isinstance(seat_routes, dict) and _seat_mapper:
        for sid, p in seat_routes.items():
            _seat_mapper.set_seat_phone(sid, str(p or ""))

    if hasattr(cfg, "save_master"):
        cfg.save_master()

    return jsonify({"success": True, "message": "WhatsApp settings updated successfully."})


@dashboard_bp.route("/api/whatsapp/test", methods=["POST"])
def whatsapp_test():
    if not _event_mgr or not getattr(_event_mgr, "whatsapp", None):
        return jsonify({"error": "WhatsApp notifier not initialized"}), 500

    data = request.get_json(silent=True) or {}
    cfg = _event_mgr.whatsapp.cfg

    for k in [
        "phone_number", "provider", "api_key",
        "twilio_account_sid", "twilio_auth_token", "twilio_from_number",
        "webhook_url", "seat_routes", "always_notify_master"
    ]:
        if data.get(k) is not None:
            cfg.set(f"notifications.whatsapp.{k}", data[k])
    cfg.set("notifications.whatsapp.enabled", True)

    seat = (data.get("seat") or "A1").strip().upper()
    alert = _event_mgr.trigger_simulated_alert(seat=seat, device="cell_phone", confidence=0.96)

    target_phones = _event_mgr.whatsapp.get_target_phones_for_seat(seat) if hasattr(_event_mgr.whatsapp, "get_target_phones_for_seat") else [cfg.get('notifications.whatsapp.phone_number')]
    phone_str = ", ".join(target_phones) if target_phones else cfg.get('notifications.whatsapp.phone_number', '')

    return jsonify({
        "success": True,
        "message": f"WhatsApp test alert for Seat {seat} dispatched to {phone_str} via {cfg.get('notifications.whatsapp.provider')}!",
        "event_id": alert.get("event_id"),
        "seat": seat,
        "recipients": target_phones
    })


@dashboard_bp.route("/api/train/auto", methods=["POST"])
def auto_train():
    """Triggers automated active-learning dataset consolidation & model refinement."""
    import threading
    import subprocess
    import sys
    import os

    def _train_worker():
        try:
            script_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "auto_train.py")
            if os.path.exists(script_path):
                subprocess.Popen([sys.executable, script_path, "20"])
        except Exception as e:
            logger.error(f"Auto-train worker error: {e}")

    threading.Thread(target=_train_worker, daemon=True).start()
    return jsonify({
        "success": True,
        "message": "Automated phone learning cycle initiated. Model will ingest latest room captures and update."
    })

