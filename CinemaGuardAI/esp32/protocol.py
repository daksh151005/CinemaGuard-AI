"""
CinemaGuard AI — ESP32 JSON Lines Serial Protocol
Defines standardized message schemas and validation for Pi <-> ESP32 hardware bridge.
"""

import json
import logging
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger("cinemaguard.esp32")

# Permitted states in ESP32 finite state machine
VALID_STATES = [
    "BOOT",
    "INITIALIZING",
    "READY",
    "MONITORING",
    "DETECTION_CANDIDATE",
    "ALERT",
    "RESETTING",
    "ERROR",
    "COMMUNICATION_LOST"
]


class SerialProtocol:
    """Encodes and decodes JSON Lines packets between Pi and ESP32."""

    @staticmethod
    def encode_system_state(state: str) -> str:
        if state not in VALID_STATES:
            logger.warning(f"Unrecognized state {state}, defaulting to READY")
            state = "READY"
        msg = {"type": "system", "state": state}
        return json.dumps(msg) + "\n"

    @staticmethod
    def encode_alert(event_id: str, device: str, seat: str, confidence: float, buzzer: bool = True) -> str:
        msg = {
            "type": "alert",
            "event_id": event_id,
            "device": device,
            "seat": seat,
            "confidence": round(float(confidence), 3),
            "buzzer": bool(buzzer)
        }
        return json.dumps(msg) + "\n"

    @staticmethod
    def encode_buzzer(enabled: bool) -> str:
        return json.dumps({"type": "buzzer", "enabled": bool(enabled)}) + "\n"

    @staticmethod
    def encode_reset() -> str:
        return json.dumps({"type": "reset"}) + "\n"

    @staticmethod
    def encode_heartbeat() -> str:
        return json.dumps({"type": "heartbeat"}) + "\n"

    @staticmethod
    def encode_ir_query() -> str:
        return json.dumps({"type": "ir_query"}) + "\n"

    @staticmethod
    def decode_message(line: str) -> Tuple[bool, Optional[Dict[str, Any]], str]:
        """
        Parses inbound line from ESP32.
        Returns: (is_valid, parsed_dict, error_message)
        """
        clean_line = line.strip()
        if not clean_line:
            return False, None, "Empty line"

        # Filter out ESP32 bootloader and ROM banner noise
        if clean_line.startswith(("rst:", "load:", "ets ", "configsip:", "clk_drv:", "mode:", "ho 0", "entry ")):
            return False, None, "Bootloader noise"

        try:
            payload = json.loads(clean_line)
        except json.JSONDecodeError as e:
            # Fallback parser for plaintext debug/test firmware output from ESP32
            upper_line = clean_line.upper()
            if "OBJECT DETECTED" in upper_line or "OBJECT_DETECTED" in upper_line or "🔴" in clean_line:
                return True, {"type": "ir_event", "ir_active": True, "raw": 0}, ""
            elif "CLEAR" in upper_line or "NO OBJECT" in upper_line or "NO_OBJECT" in upper_line or "IDLE" in upper_line or "🟢" in clean_line:
                return True, {"type": "ir_event", "ir_active": False, "raw": 1}, ""
            elif "CINEMAGUARD" in upper_line or "STARTED" in upper_line or "READY" in upper_line:
                return True, {"type": "status", "state": "READY"}, ""
            return False, None, f"Malformed JSON: {e}"

        if not isinstance(payload, dict):
            return False, None, "Payload is not a JSON object"

        msg_type = payload.get("type")
        if not msg_type:
            return False, None, "Missing 'type' field in payload"

        if msg_type == "status":
            if "state" not in payload:
                return False, None, "Status message missing 'state'"
        elif msg_type == "button":
            if payload.get("button") not in ["TEST", "RESET"]:
                return False, None, f"Unknown button: {payload.get('button')}"
        elif msg_type in ["ir_status", "ir_event"]:
            if "ir_active" not in payload and "active" not in payload:
                return False, None, "IR message missing 'ir_active' field"
        elif msg_type == "error":
            if "code" not in payload:
                return False, None, "Error message missing 'code'"
        elif msg_type == "heartbeat":
            pass
        else:
            logger.warning(f"Received unknown message type: {msg_type}")

        return True, payload, ""
