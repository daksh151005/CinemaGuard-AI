"""
Tests for Phases 5, 6, 7: Seat Mapper, Evidence Manager, and SQLite Database
"""

import os
import shutil
import sys
import tempfile
import time
import unittest
import numpy as np

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:
    from seats.seat_mapper import SeatMapper
    from evidence.evidence_manager import EvidenceManager
    from database.db import DatabaseManager
except ImportError:
    from CinemaGuardAI.seats.seat_mapper import SeatMapper
    from CinemaGuardAI.evidence.evidence_manager import EvidenceManager
    from CinemaGuardAI.database.db import DatabaseManager


class TestPhase567(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "test.db")
        self.ev_dir = os.path.join(self.temp_dir, "evidence")

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_seat_mapper(self):
        mapper = SeatMapper()
        self.assertGreater(len(mapper.seats), 0)

        # Point inside A1: (x=0.10, y=0.30) normalized on 640x360 frame
        # Bounding box around (64, 108)
        box = (50, 90, 80, 120)
        seat = mapper.map_box_to_seat(box, 640, 360)
        self.assertEqual(seat, "A1")

        # Point outside all seats (top edge: y=10)
        outside_box = (10, 5, 40, 15)
        seat_outside = mapper.map_box_to_seat(outside_box, 640, 360)
        self.assertEqual(seat_outside, "UNKNOWN")

    def test_database_operations(self):
        db = DatabaseManager(self.db_path)
        event_id = "CG-TEST-0001"
        row_id = db.insert_event(
            event_id=event_id,
            seat="A1",
            device="cell_phone",
            confidence=0.88,
            model_version="1.0",
            is_test=True
        )
        self.assertGreater(row_id, 0)

        evt = db.get_event_by_id(event_id)
        self.assertIsNotNone(evt)
        self.assertEqual(evt["seat"], "A1")
        self.assertEqual(evt["device"], "cell_phone")
        self.assertEqual(evt["is_test"], 1)

    def test_evidence_manager_async(self):
        ev = EvidenceManager(self.ev_dir)
        raw = np.zeros((360, 640, 3), dtype=np.uint8)
        annot = raw.copy()

        meta = ev.record_alert_evidence(
            event_id="CG-TEST-0002",
            raw_frame=raw,
            annotated_frame=annot,
            seat="B2",
            device="camera",
            confidence=0.92,
            bbox=(10, 10, 50, 50),
            model_name="cinemaguard_best.onnx",
            model_version="1.0",
            is_test=True
        )
        self.assertIsNotNone(meta)
        # Wait briefly for worker pool
        time.sleep(0.3)
        ev.shutdown()

        recent = ev.get_recent_evidence()
        self.assertGreaterEqual(len(recent), 1)
        self.assertEqual(recent[0]["seat"], "B2")


if __name__ == "__main__":
    unittest.main()
