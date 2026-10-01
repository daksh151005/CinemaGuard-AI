"""
Tests for Phases 11 & 12: Pi <-> ESP32 Event Synchronization and Lifecycle
"""

import os
import shutil
import sys
import tempfile
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from CinemaGuardAI.alerts.event_manager import EventManager
from CinemaGuardAI.database.db import DatabaseManager
from CinemaGuardAI.evidence.evidence_manager import EvidenceManager
from CinemaGuardAI.seats.seat_mapper import SeatMapper
from CinemaGuardAI.esp32.serial_manager import ESP32SerialManager


class TestPhase1112(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "test_events.db")
        self.ev_dir = os.path.join(self.temp_dir, "test_evidence")

        self.db = DatabaseManager(self.db_path)
        self.ev = EvidenceManager(self.ev_dir)
        self.seats = SeatMapper()
        self.esp32 = ESP32SerialManager()

        self.mgr = EventManager(
            seat_mapper=self.seats,
            evidence_mgr=self.ev,
            esp32_serial=self.esp32,
            db_mgr=self.db
        )

    def tearDown(self):
        self.esp32.stop()
        self.ev.shutdown()
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_simulated_alert_lifecycle(self):
        # 1. Initially READY
        self.mgr.reset_system()
        state = self.mgr.system_state.to_dict()
        self.assertEqual(state["system"], "READY")
        self.assertIsNone(state["current_alert"])

        # 2. Trigger simulated alert
        alert = self.mgr.trigger_simulated_alert(seat="B3", device="cell_phone", confidence=0.95)
        self.assertTrue(alert["event_id"].startswith("CG-"))
        self.assertEqual(alert["seat"], "B3")
        self.assertEqual(alert["is_test"], True)

        state = self.mgr.system_state.to_dict()
        self.assertEqual(state["system"], "ALERT")
        self.assertIsNotNone(state["current_alert"])
        self.assertEqual(state["current_alert"]["seat"], "B3")

        # 3. Check SQLite persistence
        db_evt = self.db.get_event_by_id(alert["event_id"])
        self.assertIsNotNone(db_evt)
        self.assertEqual(db_evt["status"], "ACTIVE")

        # 4. Reset clears alert
        self.mgr.reset_system()
        state_after_reset = self.mgr.system_state.to_dict()
        self.assertEqual(state_after_reset["system"], "READY")
        self.assertIsNone(state_after_reset["current_alert"])


if __name__ == "__main__":
    unittest.main()
