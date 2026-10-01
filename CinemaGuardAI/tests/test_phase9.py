"""
Tests for Phase 9: ESP32 JSON Lines Serial Protocol and State Machine
"""

import json
import os
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:
    from esp32.protocol import SerialProtocol, VALID_STATES
except ImportError:
    from CinemaGuardAI.esp32.protocol import SerialProtocol, VALID_STATES


class TestPhase9(unittest.TestCase):

    def test_encode_messages(self):
        # 1. System state
        sys_msg = SerialProtocol.encode_system_state("READY")
        self.assertTrue(sys_msg.endswith("\n"))
        parsed = json.loads(sys_msg)
        self.assertEqual(parsed["type"], "system")
        self.assertEqual(parsed["state"], "READY")

        # 2. Alert
        alert_msg = SerialProtocol.encode_alert("CG-000001", "cell_phone", "B12", 0.912, buzzer=True)
        parsed_alert = json.loads(alert_msg)
        self.assertEqual(parsed_alert["type"], "alert")
        self.assertEqual(parsed_alert["event_id"], "CG-000001")
        self.assertEqual(parsed_alert["seat"], "B12")
        self.assertEqual(parsed_alert["confidence"], 0.912)
        self.assertTrue(parsed_alert["buzzer"])

        # 3. Buzzer toggle
        buzz_off = SerialProtocol.encode_buzzer(False)
        self.assertFalse(json.loads(buzz_off)["enabled"])

        # 4. Reset and Heartbeat
        self.assertEqual(json.loads(SerialProtocol.encode_reset())["type"], "reset")
        self.assertEqual(json.loads(SerialProtocol.encode_heartbeat())["type"], "heartbeat")

    def test_decode_messages(self):
        # Valid status
        ok, data, err = SerialProtocol.decode_message('{"type":"status","state":"READY"}\n')
        self.assertTrue(ok)
        self.assertEqual(data["state"], "READY")

        # Valid button event
        ok, data, err = SerialProtocol.decode_message('{"type":"button","button":"RESET"}\n')
        self.assertTrue(ok)
        self.assertEqual(data["button"], "RESET")

        # Malformed JSON
        ok, data, err = SerialProtocol.decode_message('{"type":"status", broken}\n')
        self.assertFalse(ok)
        self.assertIn("Malformed JSON", err)

        # Valid IR sensor event
        ok, data, err = SerialProtocol.decode_message('{"type":"ir_status","ir_active":true,"raw_val":0}\n')
        self.assertTrue(ok)
        self.assertTrue(data["ir_active"])

        # Status with IR active
        ok, data, err = SerialProtocol.decode_message('{"type":"status","state":"MONITORING","ir_active":true}\n')
        self.assertTrue(ok)
        self.assertEqual(data["state"], "MONITORING")
        self.assertTrue(data["ir_active"])


if __name__ == "__main__":
    unittest.main()
