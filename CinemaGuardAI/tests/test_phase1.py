"""
Tests for Phase 1: Configuration, Logging, and Diagnostics
"""

import os
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:
    from config.loader import ConfigLoader, get_config
    from logging_config import setup_logging
    from camera.diagnostics import check_python, check_opencv, check_storage
except ImportError:
    from CinemaGuardAI.config.loader import ConfigLoader, get_config
    from CinemaGuardAI.logging_config import setup_logging
    from CinemaGuardAI.camera.diagnostics import check_python, check_opencv, check_storage


class TestPhase1(unittest.TestCase):

    def setUp(self):
        self.root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.config = ConfigLoader(self.root_dir)

    def test_config_loading(self):
        """Verify master and modular configs are loaded."""
        self.assertEqual(self.config.get("camera.width"), 640)
        self.assertEqual(self.config.get("camera.height"), 360)
        self.assertEqual(self.config.get("ai.confidence_threshold"), 0.55)
        self.assertEqual(self.config.get("esp32.baudrate"), 115200)

    def test_path_resolution(self):
        """Verify relative paths resolve correctly."""
        resolved = self.config.resolve_path("evidence")
        self.assertTrue(os.path.isabs(resolved))
        self.assertTrue(resolved.endswith("evidence"))

    def test_logging_setup(self):
        """Verify rotating loggers create required log files."""
        setup_logging(self.root_dir)
        log_dir = self.config.resolve_path("logs")
        self.assertTrue(os.path.exists(log_dir))
        self.assertTrue(os.path.exists(os.path.join(log_dir, "system.log")))

    def test_diagnostics_checks(self):
        """Verify fundamental diagnostic routines."""
        py_ok, _ = check_python()
        self.assertTrue(py_ok)
        cv_ok, _ = check_opencv()
        self.assertTrue(cv_ok)
        storage_ok, _ = check_storage(self.root_dir)
        self.assertTrue(storage_ok)


if __name__ == "__main__":
    unittest.main()
