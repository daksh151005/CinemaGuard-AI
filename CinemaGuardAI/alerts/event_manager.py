"""
CinemaGuard AI — Central Event Manager (Single Authority for Alert State)
Coordinates AI confirmations, seat mapping, evidence storage, SQLite persistence,
and physical ESP32 hardware synchronization.
"""

from collections import deque
import datetime
import logging
import threading
import time
from typing import Dict, List, Optional, Tuple
import numpy as np

try:
    from ai.detector import Detection
    from ai.tracker import TrackedObject
    from seats.seat_mapper import SeatMapper
    from evidence.evidence_manager import EvidenceManager
    from database.db import DatabaseManager, get_db
    from esp32.serial_manager import ESP32SerialManager
    from config.loader import get_config
    from alerts.whatsapp_notifier import WhatsAppNotifier
except (ImportError, ValueError):
    try:
        from ..ai.detector import Detection
        from ..ai.tracker import TrackedObject
        from ..seats.seat_mapper import SeatMapper
        from ..evidence.evidence_manager import EvidenceManager
        from ..database.db import DatabaseManager, get_db
        from ..esp32.serial_manager import ESP32SerialManager
        from ..config.loader import get_config
        from .whatsapp_notifier import WhatsAppNotifier
    except (ImportError, ValueError):
        from CinemaGuardAI.ai.detector import Detection
        from CinemaGuardAI.ai.tracker import TrackedObject
        from CinemaGuardAI.seats.seat_mapper import SeatMapper
        from CinemaGuardAI.evidence.evidence_manager import EvidenceManager
        from CinemaGuardAI.database.db import DatabaseManager, get_db
        from CinemaGuardAI.esp32.serial_manager import ESP32SerialManager
        from CinemaGuardAI.config.loader import get_config
        from CinemaGuardAI.alerts.whatsapp_notifier import WhatsAppNotifier

logger = logging.getLogger("cinemaguard.events")


class SystemState:
    """Thread-safe snapshot of global system health and alert state."""

    def __init__(self):
        self.state: str = "READY"  # READY | MONITORING | DETECTION_CANDIDATE | ALERT | ERROR
        self.camera_status: str = "OFFLINE"
        self.ai_status: str = "OFFLINE"
        self.esp32_status: str = "OFFLINE"
        self.ir_sensor_status: str = "IDLE"
        self.ir_sensor_active: bool = False
        self.buzzer_enabled: bool = True
        self.current_alert: Optional[Dict] = None
        self.current_candidate: Optional[Dict] = None
        self.latest_detections: List[Dict] = []
        self.last_state_change: float = time.time()
        self._lock = threading.Lock()

    def update(self, **kwargs) -> None:
        with self._lock:
            changed = False
            for k, v in kwargs.items():
                if hasattr(self, k) and getattr(self, k) != v:
                    setattr(self, k, v)
                    changed = True
            if changed:
                self.last_state_change = time.time()

    def to_dict(self) -> Dict:
        with self._lock:
            return {
                "system": self.state,
                "camera": self.camera_status,
                "ai": self.ai_status,
                "esp32": self.esp32_status,
                "ir_sensor": self.ir_sensor_status,
                "ir_sensor_active": self.ir_sensor_active,
                "buzzer_enabled": self.buzzer_enabled,
                "current_alert": self.current_alert.copy() if self.current_alert else None,
                "current_candidate": self.current_candidate.copy() if self.current_candidate else None,
                "latest_detections": self.latest_detections.copy() if self.latest_detections else [],
                "timestamp": self.last_state_change
            }


class EventManager:
    """The central authority for alert lifecycles and hardware-software synchronization."""

    _instance: Optional["EventManager"] = None
    _init_lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        with cls._init_lock:
            if cls._instance is None:
                cls._instance = super(EventManager, cls).__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(
        self,
        seat_mapper: Optional[SeatMapper] = None,
        evidence_mgr: Optional[EvidenceManager] = None,
        esp32_serial: Optional[ESP32SerialManager] = None,
        db_mgr: Optional[DatabaseManager] = None
    ):
        if getattr(self, "_initialized", False):
            return

        cfg = get_config()
        self.cfg = cfg
        self.system_state = SystemState()
        self.seat_mapper = seat_mapper or SeatMapper()
        self.evidence_mgr = evidence_mgr or EvidenceManager()
        self.esp32 = esp32_serial or ESP32SerialManager()
        self.db = db_mgr or get_db()
        self.whatsapp = WhatsAppNotifier(self.cfg, seat_mapper=self.seat_mapper)

        self.event_counter = max(self.db.get_event_count(), self.db.get_max_event_id_number())
        self._lock = threading.RLock()
        self.event_history = deque(maxlen=50)

        # Wire ESP32 physical button & sensor callbacks
        self.esp32.register_button_callback(self._handle_esp32_button)
        self.esp32.register_ir_callback(self._handle_esp32_ir)

        self._initialized = True

    def _generate_event_id(self) -> str:
        with self._lock:
            max_num = max(self.event_counter, self.db.get_max_event_id_number())
            self.event_counter = max_num + 1
            return f"CG-{self.event_counter:06d}"

    def _handle_esp32_button(self, button_name: str) -> None:
        """Invoked when the physical TEST or RESET button on the ESP32 is pressed."""
        if button_name == "RESET":
            logger.info("Physical RESET button detected from ESP32. Clearing alert.")
            self.reset_system(source="ESP32_HARDWARE_BUTTON")
        elif button_name == "TEST":
            logger.info("Physical TEST button detected from ESP32. Generating simulated alert.")
            self.trigger_simulated_alert(seat="A1", device="cell_phone")

    def _handle_esp32_ir(self, active: bool) -> None:
        """Invoked when the physical IR sensor on the ESP32 changes state."""
        status_str = "TRIGGERED" if active else "IDLE"
        logger.info(f"ESP32 IR Sensor state changed: {status_str}")
        self.system_state.update(ir_sensor_active=active, ir_sensor_status=status_str)

    def process_confirmed_candidate(
        self,
        candidate: TrackedObject,
        raw_frame: Optional[np.ndarray],
        annotated_frame: Optional[np.ndarray],
        frame_w: int,
        frame_h: int,
        model_name: str,
        model_version: str
    ) -> Optional[Dict]:
        """
        Elevates a temporally confirmed track to an official CinemaGuard alert event.
        Guarantees:
        - Geometric seat mapping (with UNKNOWN fallback).
        - No duplicate alert spamming for continuous tracks.
        - Synchronous update across DB, Evidence, Dashboard, and ESP32.
        """
        with self._lock:
            if candidate.alert_triggered:
                return None  # Track already alerted

            # 1. Map Seat
            seat_id = self.seat_mapper.map_box_to_seat(
                candidate.current_bbox,
                frame_w,
                frame_h,
                min_confidence=0.15,
                actual_confidence=candidate.average_confidence
            )

            # Check seat cooldown to avoid duplicate bursts (only for known seats)
            if seat_id != "UNKNOWN" and self.evidence_mgr.is_in_cooldown(seat_id):
                logger.info(f"Seat {seat_id} is in alert cooldown. Suppressing duplicate trigger.")
                candidate.alert_triggered = True
                return None

            # 2. Mark track as alerted
            event_id = self._generate_event_id()
            candidate.alert_triggered = True
            candidate.event_id = event_id
            candidate.assigned_seat = seat_id

            logger.info(f"CONFIRMED ALERT: {event_id} | Seat: {seat_id} | Device: {candidate.class_name} | Conf: {candidate.average_confidence:.2f}")

            # 3. Capture Evidence (Async non-blocking)
            evidence_meta = self.evidence_mgr.record_alert_evidence(
                event_id=event_id,
                raw_frame=raw_frame,
                annotated_frame=annotated_frame,
                seat=seat_id,
                device=candidate.class_name,
                confidence=candidate.average_confidence,
                bbox=candidate.current_bbox,
                model_name=model_name,
                model_version=model_version,
                is_test=False
            )

            evidence_rel_path = evidence_meta.get("evidence_path") if evidence_meta else None
            ir_confirmed = bool(getattr(candidate, "ir_corroborated", False) or getattr(self.esp32, "ir_sensor_active", False))

            # 4. Insert into SQLite Database
            self.db.insert_event(
                event_id=event_id,
                seat=seat_id,
                device=candidate.class_name,
                confidence=candidate.average_confidence,
                evidence_path=evidence_rel_path,
                model_version=model_version,
                is_test=False,
                status="ACTIVE",
                ir_confirmed=ir_confirmed
            )

            # Insert detection record
            self.db.insert_detection(
                event_id=event_id,
                track_id=candidate.track_id,
                timestamp=time.time(),
                class_name=candidate.class_name,
                confidence=candidate.average_confidence,
                bbox=list(candidate.current_bbox)
            )

            # 5. Build Alert Object
            alert_payload = {
                "event_id": event_id,
                "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "seat": seat_id,
                "device": candidate.class_name,
                "confidence": round(candidate.average_confidence, 3),
                "bbox": list(candidate.current_bbox),
                "is_test": False,
                "status": "ACTIVE",
                "ir_confirmed": ir_confirmed
            }

            self.event_history.appendleft(alert_payload)
            self.system_state.update(state="ALERT", current_alert=alert_payload)

            # 6. Dispatch to ESP32 Hardware
            self.esp32.send_alert(
                event_id=event_id,
                device=candidate.class_name,
                seat=seat_id,
                confidence=candidate.average_confidence
            )

            # 7. Dispatch to WhatsApp Notifier
            if self.whatsapp:
                self.whatsapp.send_alert_async(
                    event_id=event_id,
                    seat=seat_id,
                    device=candidate.class_name,
                    confidence=candidate.average_confidence,
                    evidence_path=evidence_rel_path,
                    timestamp=alert_payload["timestamp"],
                    is_test=False,
                    ir_confirmed=ir_confirmed
                )

            return alert_payload

    def trigger_simulated_alert(self, seat: str = "A3", device: str = "cell_phone", confidence: float = 0.94) -> Dict:
        """Generates an honest simulated alert marked test=true for testing and demonstrations."""
        with self._lock:
            event_id = self._generate_event_id()
            dt_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            # Create synthetic test frames for evidence
            raw_test = np.zeros((360, 640, 3), dtype=np.uint8)
            raw_test[:] = (20, 18, 15)
            annot_test = raw_test.copy()

            self.evidence_mgr.record_alert_evidence(
                event_id=event_id,
                raw_frame=raw_test,
                annotated_frame=annot_test,
                seat=seat,
                device=device,
                confidence=confidence,
                bbox=(100, 100, 200, 200),
                model_name="SIMULATION",
                model_version="1.0",
                is_test=True
            )

            self.db.insert_event(
                event_id=event_id,
                seat=seat,
                device=device,
                confidence=confidence,
                evidence_path=f"evidence/{datetime.datetime.now().strftime('%Y/%m')}/{event_id}",
                model_version="1.0-SIM",
                is_test=True,
                status="ACTIVE"
            )

            alert_payload = {
                "event_id": event_id,
                "timestamp": dt_str,
                "seat": seat,
                "device": device,
                "confidence": confidence,
                "is_test": True,
                "status": "ACTIVE"
            }

            self.event_history.appendleft(alert_payload)
            self.system_state.update(state="ALERT", current_alert=alert_payload)

            # Dispatch to physical hardware
            self.esp32.send_alert(
                event_id=event_id,
                device=device,
                seat=seat,
                confidence=confidence
            )

            # Dispatch to WhatsApp Notifier
            if self.whatsapp:
                self.whatsapp.send_alert_async(
                    event_id=event_id,
                    seat=seat,
                    device=device,
                    confidence=confidence,
                    evidence_path=f"evidence/{datetime.datetime.now().strftime('%Y/%m')}/{event_id}",
                    timestamp=dt_str,
                    is_test=True
                )

            logger.info(f"Simulated alert dispatched: {event_id}")
            return alert_payload

    def set_buzzer(self, enabled: bool) -> bool:
        """Toggles hardware & dashboard alert buzzer (default: True)."""
        self.system_state.update(buzzer_enabled=bool(enabled))
        if self.esp32:
            return self.esp32.set_buzzer(bool(enabled))
        return True

    def reset_system(self, source: str = "OPERATOR_DASHBOARD") -> bool:
        """Clears active alert and returns entire system state to READY."""
        with self._lock:
            active_alert = self.system_state.current_alert
            if active_alert:
                evt_id = active_alert.get("event_id")
                if evt_id:
                    self.db.update_event_status(evt_id, "RESOLVED")

            self.system_state.update(state="READY", current_alert=None)
            self.esp32.send_reset()
            logger.info(f"System reset executed from {source}. System returned to READY.")
            return True
