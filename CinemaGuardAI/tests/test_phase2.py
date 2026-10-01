"""
Tests for Phase 2: Central CameraManager and Single Camera Owner Architecture
"""

import time
import unittest
from CinemaGuardAI.camera.manager import CameraManager


class TestPhase2(unittest.TestCase):

    def test_singleton_camera_manager(self):
        cam1 = CameraManager()
        cam2 = CameraManager()
        self.assertIs(cam1, cam2, "CameraManager must be a strict singleton to avoid multiple Picamera2 instances.")

    def test_camera_lifecycle_and_frames(self):
        cam = CameraManager()
        started = cam.start()
        self.assertTrue(started, "CameraManager must start cleanly with hardware or mock fallback.")

        # Allow worker thread to capture a few frames
        time.sleep(0.5)

        valid, frame, frame_id, ts = cam.get_latest_frame()
        self.assertTrue(valid, "Camera must return a valid frame.")
        self.assertIsNotNone(frame)
        self.assertGreater(frame_id, 0)
        self.assertGreater(ts, 0.0)

        # Check telemetry
        telemetry = cam.get_telemetry()
        self.assertIn(telemetry["status"], ["OK", "DEGRADED"])
        self.assertGreaterEqual(telemetry["total_frames"], 1)

        cam.stop()
        self.assertEqual(cam.camera_status, "OFFLINE")


if __name__ == "__main__":
    unittest.main()
