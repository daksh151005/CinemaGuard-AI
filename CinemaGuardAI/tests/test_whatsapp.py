"""
Unit tests for WhatsApp Alert Notification Engine
"""

import unittest
from CinemaGuardAI.alerts.whatsapp_notifier import WhatsAppNotifier


class TestWhatsAppNotifier(unittest.TestCase):

    def setUp(self):
        self.notifier = WhatsAppNotifier()

    def test_message_formatting(self):
        msg = self.notifier.format_alert_message(
            event_id="CG-000005",
            seat="B2",
            device="cell_phone",
            confidence=0.88,
            timestamp="2026-09-26 02:40:00",
            evidence_url="http://192.168.1.23:8080/evidence/2026/09/CG-000005/annotated.jpg",
            is_test=False
        )
        self.assertIn("CINEMAGUARD AI SURVEILLANCE ALERT", msg)
        self.assertIn("CG-000005", msg)
        self.assertIn("Seat Location*: B2", msg)
        self.assertIn("MOBILE PHONE", msg)
        self.assertIn("88%", msg)
        self.assertIn("evidence/2026/09/CG-000005/annotated.jpg", msg)

    def test_simulated_alert_tag(self):
        msg = self.notifier.format_alert_message(
            event_id="CG-000006",
            seat="A3",
            device="camera",
            confidence=0.92,
            timestamp="2026-09-26 02:41:00",
            evidence_url="http://192.168.1.23:8080/evidence/2026/09/CG-000006/annotated.jpg",
            is_test=True
        )
        self.assertIn("[SIMULATED TEST]", msg)
        self.assertIn("RECORDING CAMERA", msg)

    def test_multi_recipient_parsing(self):
        raw = "+916306888589, +919872788589; +14155238886\n+919999999999"
        parsed = self.notifier._parse_recipients(raw)
        self.assertEqual(len(parsed), 4)
        self.assertIn("+916306888589", parsed)
        self.assertIn("+919872788589", parsed)
        self.assertIn("+14155238886", parsed)
        self.assertIn("+919999999999", parsed)

    def test_seat_routing_resolution(self):
        # Configure seat routes
        self.notifier.cfg.set("notifications.whatsapp.phone_number", "+916306888589")
        self.notifier.cfg.set("notifications.whatsapp.seat_routes", {
            "A1": "+911111111111",
            "B2": "+912222222222"
        })
        self.notifier.cfg.set("notifications.whatsapp.always_notify_master", False)

        # Seat A1 routes to A1's phone only
        a1_recipients = self.notifier.get_target_phones_for_seat("A1")
        self.assertEqual(a1_recipients, ["+911111111111"])

        # Seat B2 routes to B2's phone only
        b2_recipients = self.notifier.get_target_phones_for_seat("B2")
        self.assertEqual(b2_recipients, ["+912222222222"])

        # Unrouted seat C1 falls back to master phone
        c1_recipients = self.notifier.get_target_phones_for_seat("C1")
        self.assertEqual(c1_recipients, ["+916306888589"])

    def test_seat_routing_with_always_notify_master(self):
        self.notifier.cfg.set("notifications.whatsapp.phone_number", "+916306888589")
        self.notifier.cfg.set("notifications.whatsapp.seat_routes", {
            "A1": "+911111111111"
        })
        self.notifier.cfg.set("notifications.whatsapp.always_notify_master", True)

        # Seat A1 routes to A1's phone AND master phone
        a1_recipients = self.notifier.get_target_phones_for_seat("A1")
        self.assertIn("+911111111111", a1_recipients)
        self.assertIn("+916306888589", a1_recipients)
        self.assertEqual(len(a1_recipients), 2)


if __name__ == "__main__":
    unittest.main()
