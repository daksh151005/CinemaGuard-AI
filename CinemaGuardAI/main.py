#!/usr/bin/env python3
"""
CinemaGuard AI — Master Unified Edge Surveillance Engine
Coordinates CameraManager, Edge AI Inference, Seat Localization, Evidence Recording,
Physical ESP32 Synchronization, and Animated Web Dashboard in a single process.
"""

import argparse
import logging
import os
import signal
import sys
import threading
import time
import cv2

# Ensure project root is in PYTHONPATH
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from config.loader import get_config
from logging_config import setup_logging
from camera.manager import CameraManager
from camera.diagnostics import run_full_diagnostics
from ai.yolo_detector import YOLODetector
from ai.tracker import TemporalTracker
from seats.seat_mapper import SeatMapper
from evidence.evidence_manager import EvidenceManager
from database.db import DatabaseManager
from esp32.serial_manager import ESP32SerialManager
from alerts.event_manager import EventManager
from dashboard.app import create_app
from dashboard.routes import init_dashboard_routes

logger = logging.getLogger("cinemaguard.system")


class CinemaGuardSystem:
    """Master controller managing the complete lifecycle of CinemaGuard AI."""

    def __init__(self):
        self.cfg = get_config(PROJECT_ROOT)
        setup_logging(PROJECT_ROOT)

        logger.info("=" * 65)
        logger.info("       CINEMAGUARD AI — EDGE SURVEILLANCE SYSTEM")
        logger.info("=" * 65)

        # 1. Run startup self-test (Section 22)
        self._run_startup_self_test()

        # 2. Initialize Database
        self.db = DatabaseManager()

        # 3. Initialize Camera Manager (Single Camera Owner)
        self.camera = CameraManager()

        # 4. Initialize AI Subsystem
        self.detector = YOLODetector()
        self.tracker = TemporalTracker()

        # 5. Initialize Seat Mapper & Evidence Manager
        self.seat_mapper = SeatMapper()
        self.evidence_mgr = EvidenceManager()

        # 6. Initialize ESP32 Hardware Serial Bridge
        self.esp32 = ESP32SerialManager()

        # 7. Initialize Central Event Manager (Single Authority)
        self.event_mgr = EventManager(
            seat_mapper=self.seat_mapper,
            evidence_mgr=self.evidence_mgr,
            esp32_serial=self.esp32,
            db_mgr=self.db
        )

        # Synchronize System State initial indicators
        self.event_mgr.system_state.update(
            state="READY",
            camera_status="INITIALIZING",
            ai_status="OK" if self.detector.net else "OFFLINE",
            esp32_status=self.esp32.esp32_state
        )

        # 8. Wire Dashboard Blueprint
        init_dashboard_routes(
            cam_mgr=self.camera,
            evt_mgr=self.event_mgr,
            detector=self.detector,
            seat_mapper=self.seat_mapper,
            ev_mgr=self.evidence_mgr,
            db_mgr=self.db
        )

        self.flask_app = create_app()
        self.running = False
        self._ai_worker_thread = None

    def _run_startup_self_test(self) -> None:
        """Executes self-test according to Section 22."""
        logger.info("Executing startup self-test...")
        results = run_full_diagnostics(PROJECT_ROOT, self.cfg)
        all_ok = True
        for comp, (status, detail) in results.items():
            tag = "OK" if status else "FAIL"
            logger.info(f"  {comp:<16}: {tag:<4} ({detail})")
            if not status and comp in ["Python", "OpenCV", "Active Model", "Database"]:
                all_ok = False

        if all_ok:
            logger.info("STARTUP SELF-TEST: PASSED (System Ready)")
        else:
            logger.warning("STARTUP SELF-TEST: DEGRADED (Check components above)")

    def start(self) -> None:
        """Starts all pipeline threads and the Flask web dashboard."""
        self.running = True

        # Start Camera
        self.camera.start()
        self.event_mgr.system_state.update(camera_status=self.camera.camera_status)

        # Start ESP32 Bridge
        self.esp32.start()

        # Start AI Inference Loop Thread
        self._ai_worker_thread = threading.Thread(
            target=self._ai_inference_loop,
            daemon=True,
            name="AIWorker"
        )
        self._ai_worker_thread.start()

        # Start Flask Dashboard
        host = self.cfg.get("dashboard.host", "0.0.0.0")
        port = self.cfg.get("dashboard.port", 8080)
        logger.info(f"CinemaGuard AI Web Dashboard live at http://{host}:{port}")

        self.flask_app.run(
            host=host,
            port=port,
            debug=False,
            threaded=True,
            use_reloader=False
        )

    def _ai_inference_loop(self) -> None:
        """
        Asynchronous AI worker thread.
        Consumes frames from CameraManager, runs YOLOv8 ONNX inference + NMS,
        tracks objects, checks temporal confirmation, and elevates to EventManager.
        Never blocks real-time camera capture.
        """
        logger.info("AI Worker Thread started.")
        interval = self.cfg.get("ai.inference_interval", 1)
        last_processed_frame_id = -1

        while self.running:
            valid, frame, frame_id, ts = self.camera.get_latest_frame()
            if not valid or frame is None or frame_id == last_processed_frame_id:
                time.sleep(0.01)
                continue

            last_processed_frame_id = frame_id
            if frame_id % interval != 0:
                continue

            h, w = frame.shape[:2]

            # 1. Run Detector
            try:
                detections = self.detector.infer(frame, frame_id, ts)
            except Exception as e:
                logger.error(f"Detector inference error on frame {frame_id}: {e}", exc_info=True)
                detections = []

            # 2. Update Temporal Tracker with Hardware IR sensor corroboration
            ir_active = bool(getattr(self.esp32, "ir_sensor_active", False))
            ir_seat = str(self.cfg.get("esp32.ir_sensor.seat_id", "B2"))
            annotated_dets, confirmed_candidates = self.tracker.update(
                detections,
                ts,
                ir_active=ir_active,
                seat_mapper=self.seat_mapper,
                frame_w=w,
                frame_h=h,
                ir_seat=ir_seat
            )

            # Format active tracks for multi-phone state synchronization
            fast_dwell = float(self.cfg.get("esp32.ir_sensor.fast_dwell_seconds", 3.5))
            active_tracks_list = []
            for tid, trk in self.tracker.active_tracks.items():
                cand_seat = self.seat_mapper.map_box_to_seat(
                    trk.current_bbox, w, h,
                    min_confidence=0.15,
                    actual_confidence=trk.average_confidence
                )
                target_dwell = fast_dwell if getattr(trk, "ir_corroborated", False) else 5.0
                active_tracks_list.append({
                    "track_id": tid,
                    "seat": cand_seat,
                    "device": trk.class_name,
                    "confidence": round(trk.average_confidence, 2),
                    "bbox": list(trk.current_bbox),
                    "dwell_time": getattr(trk, "dwell_time", 0.0),
                    "dwell_required": target_dwell,
                    "ir_corroborated": getattr(trk, "ir_corroborated", False),
                    "alert_triggered": trk.alert_triggered
                })

            # Prioritize threats: IR-corroborated first, then longest dwell, then highest confidence
            active_tracks_list.sort(
                key=lambda t: (
                    1 if t.get("ir_corroborated") else 0,
                    t.get("dwell_time", 0.0),
                    t.get("confidence", 0.0)
                ),
                reverse=True
            )

            # Update system state — always update latest_detections so MJPEG feed renders active boxes
            if self.event_mgr.system_state.state != "ERROR":
                if self.event_mgr.system_state.state != "ALERT":
                    if len(active_tracks_list) > 0:
                        cand_info = active_tracks_list[0]
                        self.event_mgr.system_state.update(
                            state="DETECTION_CANDIDATE",
                            current_candidate=cand_info,
                            latest_detections=active_tracks_list
                        )
                    else:
                        self.event_mgr.system_state.update(
                            state="READY",
                            current_candidate=None,
                            latest_detections=[]
                        )
                else:
                    self.event_mgr.system_state.update(
                        latest_detections=active_tracks_list
                    )

            # 3. Process Confirmed Alert Candidates
            for candidate in confirmed_candidates:
                try:
                    annotated_frame = frame.copy()
                    x1, y1, x2, y2 = candidate.current_bbox
                    cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), (0, 0, 255), 2)
                    ir_tag = " (IR+AI)" if getattr(candidate, "ir_corroborated", False) else ""
                    label = f"{candidate.class_name.upper()} {candidate.average_confidence*100:.0f}%{ir_tag}"
                    cv2.putText(annotated_frame, label, (x1, max(15, y1 - 6)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)

                    self.event_mgr.process_confirmed_candidate(
                        candidate=candidate,
                        raw_frame=frame,
                        annotated_frame=annotated_frame,
                        frame_w=w,
                        frame_h=h,
                        model_name=self.detector.model_name,
                        model_version=self.detector.model_version
                    )
                except Exception as e:
                    logger.error(f"Error processing confirmed candidate: {e}", exc_info=True)

            # Throttle loop to avoid 100% CPU burn on quad-core Cortex-A72
            time.sleep(0.02)

    def stop(self) -> None:
        """Gracefully releases all system resources."""
        logger.info("Initiating graceful system shutdown...")
        self.running = False
        if self.camera:
            self.camera.stop()
        if self.esp32:
            self.esp32.stop()
        if self.evidence_mgr:
            self.evidence_mgr.shutdown()
        logger.info("CinemaGuard AI system stopped cleanly.")


def main():
    system = CinemaGuardSystem()

    def signal_handler(sig, frame):
        logger.info("Termination signal received.")
        system.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    system.start()


if __name__ == "__main__":
    main()
