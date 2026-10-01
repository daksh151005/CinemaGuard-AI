"""
Unit tests for Mobile Phone Back Detection & Non-Phone Rejection Filtering
"""

import os
import sys
import unittest
import numpy as np

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from CinemaGuardAI.ai.yolo_detector import YOLODetector
from CinemaGuardAI.ai.postprocess import letterbox, validate_phone_geometry, enhance_low_light


class TestPhoneFiltering(unittest.TestCase):

    def setUp(self):
        self.detector = YOLODetector()

    def test_letterbox_preserves_aspect_ratio(self):
        # 640x360 16:9 input
        frame = np.zeros((360, 640, 3), dtype=np.uint8)
        lb, scale, pad_x, pad_y = letterbox(frame, (320, 320))
        self.assertEqual(lb.shape, (320, 320, 3))
        self.assertAlmostEqual(scale, 320 / 640.0, places=3)
        self.assertEqual(pad_x, 0)
        self.assertEqual(pad_y, (320 - int(360 * scale)) // 2)

    def test_geometry_filter(self):
        # 1. Valid portrait phone (width=40, height=80 in 640x360 frame)
        self.assertTrue(validate_phone_geometry((100, 100, 140, 180), 640, 360))

        # 2. Valid landscape phone (width=90, height=45 in 640x360 frame)
        self.assertTrue(validate_phone_geometry((100, 100, 190, 145), 640, 360))

        # 3. Square head / cushion (60x60 -> AR = 1.0) -> MUST BE REJECTED
        self.assertFalse(validate_phone_geometry((100, 100, 160, 160), 640, 360))

        # 4. Thin handrail / pole / wire (5x120 -> AR = 24.0) -> MUST BE REJECTED
        self.assertFalse(validate_phone_geometry((100, 100, 105, 220), 640, 360))

        # 5. Whole body / wall (> 35% of frame) -> MUST BE REJECTED
        self.assertFalse(validate_phone_geometry((50, 20, 500, 340), 640, 360))

    def test_detector_only_returns_cell_phone(self):
        # Empty frame produces 0 detections
        frame = np.full((360, 640, 3), 20, dtype=np.uint8)
        dets = self.detector.infer(frame, 1, 1.0)
        for det in dets:
            self.assertIn(det.class_name, ["cell_phone", "cell phone", "camera"])

    def test_multi_device_tracking_and_dwell(self):
        from CinemaGuardAI.ai.tracker import TemporalTracker
        from CinemaGuardAI.ai.detector import Detection
        from CinemaGuardAI.seats.seat_mapper import SeatMapper

        tracker = TemporalTracker()
        seat_mapper = SeatMapper()

        # Simulate two simultaneous recording devices:
        # Device 1: Phone in Seat B2 (x=200..250, y=180..235 in 640x360)
        # Device 2: Camera in Seat B3 (x=350..400, y=180..230 in 640x360)
        det_phone = Detection(
            class_name="cell_phone",
            confidence=0.75,
            bbox=(200, 180, 250, 235),
            timestamp=0.0,
            frame_id=1
        )
        det_camera = Detection(
            class_name="camera",
            confidence=0.82,
            bbox=(350, 180, 400, 230),
            timestamp=0.0,
            frame_id=1
        )

        seat1 = seat_mapper.map_box_to_seat(det_phone.bbox, 640, 360)
        seat2 = seat_mapper.map_box_to_seat(det_camera.bbox, 640, 360)
        self.assertEqual(seat1, "B2")
        self.assertEqual(seat2, "B3")

        # Simulate continuous video frames over 5.2 seconds
        # At t=0.0s to t=4.5s: dwell < 5.0s -> NO confirmed alerts
        for t in [0.0, 1.0, 2.0, 3.0, 4.0]:
            p = Detection("cell_phone", 0.77, (200, 180, 250, 235), t, int(t * 10))
            c = Detection("camera", 0.81, (350, 180, 400, 230), t, int(t * 10))
            _, confirmed = tracker.update([p, c], current_time=t)
            self.assertEqual(len(confirmed), 0)

        # At t=5.2s: dwell is 5.2s >= 5.0s with continuous hits -> BOTH confirmed!
        p_final = Detection("cell_phone", 0.79, (201, 180, 251, 235), 5.2, 52)
        c_final = Detection("camera", 0.84, (351, 180, 401, 230), 5.2, 52)
        _, confirmed = tracker.update([p_final, c_final], current_time=5.2)
        self.assertEqual(len(confirmed), 2)
        conf_classes = {item.class_name for item in confirmed}
        self.assertIn("cell_phone", conf_classes)
        self.assertIn("camera", conf_classes)


if __name__ == "__main__":
    unittest.main()
