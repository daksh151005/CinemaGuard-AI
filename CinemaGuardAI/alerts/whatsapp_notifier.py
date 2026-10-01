"""
CinemaGuard AI — Multi-Provider WhatsApp Alert Notifier
Supports:
1. CallMeBot WhatsApp API (100% Free, instant setup in 30 seconds)
2. Twilio WhatsApp API (Official WhatsApp Business API with direct image attachment)
3. Custom Webhook / HTTP URL (Sends POST JSON payload with evidence image URL)
All dispatches run asynchronously on a background thread pool to ensure zero impact on real-time surveillance.
"""

from concurrent.futures import ThreadPoolExecutor
import json
import logging
import os
import ssl
import urllib.parse
import urllib.request
from typing import Dict, List, Optional, Union

try:
    from ..config.loader import get_config
except (ImportError, ValueError):
    try:
        from config.loader import get_config
    except ImportError:
        from CinemaGuardAI.config.loader import get_config


logger = logging.getLogger("cinemaguard.whatsapp")


class WhatsAppNotifier:
    """Dispatches real-time WhatsApp alerts with evidence photo links and metadata."""

    def __init__(self, cfg=None, seat_mapper=None):
        self.cfg = cfg or get_config()
        self.seat_mapper = seat_mapper
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="WhatsAppNotifier")

    def _get_whatsapp_config(self) -> Dict:
        """Retrieves WhatsApp configuration from config or defaults."""
        return {
            "enabled": self.cfg.get("notifications.whatsapp.enabled", False),
            "provider": self.cfg.get("notifications.whatsapp.provider", "callmebot"), # callmebot | twilio | webhook
            "phone_number": self.cfg.get("notifications.whatsapp.phone_number", ""), # e.g. +91XXXXXXXXXX
            "api_key": self.cfg.get("notifications.whatsapp.api_key", ""), # for callmebot
            "twilio_account_sid": self.cfg.get("notifications.whatsapp.twilio_account_sid", ""),
            "twilio_auth_token": self.cfg.get("notifications.whatsapp.twilio_auth_token", ""),
            "twilio_from_number": self.cfg.get("notifications.whatsapp.twilio_from_number", "whatsapp:+14155238886"),
            "twilio_sms_number": self.cfg.get("notifications.whatsapp.twilio_sms_number", ""),
            "webhook_url": self.cfg.get("notifications.whatsapp.webhook_url", ""),
            "base_url": self.cfg.get("notifications.whatsapp.base_url", "http://192.168.1.23:8080"),
            "seat_routes": self.cfg.get("notifications.whatsapp.seat_routes", {}),
            "always_notify_master": self.cfg.get("notifications.whatsapp.always_notify_master", False)
        }

    def format_alert_message(
        self,
        event_id: str,
        seat: str,
        device: str,
        confidence: float,
        timestamp: str,
        evidence_url: str,
        is_test: bool = False,
        ir_confirmed: bool = False
    ) -> str:
        dev_display = "MOBILE PHONE" if "phone" in device.lower() else "RECORDING CAMERA"
        seat_display = seat if seat and seat != "UNKNOWN" else "Auditorium View"
        conf_percent = int(confidence * 100) if confidence <= 1.0 else int(confidence)
        test_tag = " [SIMULATED TEST]" if is_test else ""
        ir_text = "IR SENSOR TRIGGERED (Dual-Factor Verified)" if ir_confirmed else "Visual AI Detection"

        return (
            f"🚨 *CINEMAGUARD AI SURVEILLANCE ALERT*{test_tag} 🚨\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⚠️ *Threat*: Unauthorized {dev_display} Recording\n"
            f"📍 *Seat Location*: {seat_display}\n"
            f"🎯 *Confidence*: {conf_percent}%\n"
            f"⏱️ *Dwell Duration*: 5.0s (Confirmed)\n"
            f"📡 *Sensor Fusion*: {ir_text}\n"
            f"🆔 *Incident ID*: {event_id}\n"
            f"🕒 *Time*: {timestamp}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📸 *Evidence Photo*:\n{evidence_url}\n"
            f"🖥️ *Live Dashboard*:\n{self.cfg.get('notifications.whatsapp.base_url', 'http://192.168.1.23:8080')}"
        )

    def send_alert_async(
        self,
        event_id: str,
        seat: str,
        device: str,
        confidence: float,
        evidence_path: Optional[str] = None,
        timestamp: Optional[str] = None,
        is_test: bool = False,
        ir_confirmed: bool = False
    ):
        """Asynchronously dispatches WhatsApp notification without blocking camera/AI."""
        self._executor.submit(
            self._send_alert_worker,
            event_id,
            seat,
            device,
            confidence,
            evidence_path,
            timestamp,
            is_test,
            ir_confirmed
        )

    def get_target_phones_for_seat(self, seat: str) -> List[str]:
        """Resolves target recipient phone numbers for a given seat using config & seat_mapper."""
        config = self._get_whatsapp_config()
        seat_upper = (seat or "").strip().upper()
        seat_routes = config.get("seat_routes", {}) or {}

        # 1. Check seat_routes in config
        seat_target = seat_routes.get(seat_upper) or seat_routes.get(seat)

        # 2. Check seat_mapper layout.json if not in config
        if not seat_target and self.seat_mapper:
            seat_target = self.seat_mapper.get_seat_phone(seat_upper)

        target_phones = []
        if seat_target:
            target_phones.extend(self._parse_recipients(seat_target))
            if config.get("always_notify_master", False) and config.get("phone_number"):
                for master_p in self._parse_recipients(config.get("phone_number")):
                    if master_p not in target_phones:
                        target_phones.append(master_p)
        else:
            target_phones = self._parse_recipients(config.get("phone_number", ""))

        return target_phones

    def _send_alert_worker(
        self,
        event_id: str,
        seat: str,
        device: str,
        confidence: float,
        evidence_path: Optional[str],
        timestamp: Optional[str],
        is_test: bool,
        ir_confirmed: bool = False
    ) -> bool:
        config = self._get_whatsapp_config()
        if not config["enabled"]:
            logger.debug("WhatsApp notifications disabled in configuration. Skipping.")
            return False

        base_url = config["base_url"].rstrip("/")
        if evidence_path:
            norm_path = evidence_path.strip("/")
            if norm_path.startswith("evidence/"):
                evidence_url = f"{base_url}/{norm_path}/annotated.jpg"
            else:
                evidence_url = f"{base_url}/evidence/{norm_path}/annotated.jpg"
        else:
            evidence_url = f"{base_url}/video_feed"

        message = self.format_alert_message(
            event_id=event_id,
            seat=seat,
            device=device,
            confidence=confidence,
            timestamp=timestamp or "Just Now",
            evidence_url=evidence_url,
            is_test=is_test,
            ir_confirmed=ir_confirmed
        )

        target_phones = self.get_target_phones_for_seat(seat)
        seat_upper = (seat or "").strip().upper()
        if target_phones:
            logger.info(f"🎯 Alert recipients for Seat {seat_upper}: {target_phones}")
        else:
            logger.warning(f"No recipient phone numbers configured for alert {event_id} (Seat: {seat}).")
            return False

        active_config = dict(config)
        active_config["phone_number"] = target_phones

        provider = active_config["provider"].lower()
        logger.info(f"Dispatching WhatsApp alert via {provider} for {event_id} (Seat: {seat}) to {target_phones}...")

        try:
            if provider == "callmebot":
                return self._send_callmebot(active_config, message)
            elif provider == "twilio":
                return self._send_twilio(active_config, message, evidence_url)
            elif provider == "webhook":
                return self._send_webhook(active_config, {
                    "event": "CINEMAGUARD_ALERT",
                    "event_id": event_id,
                    "seat": seat,
                    "device": device,
                    "confidence": confidence,
                    "timestamp": timestamp,
                    "evidence_url": evidence_url,
                    "message": message,
                    "is_test": is_test,
                    "recipients": target_phones
                })
            else:
                logger.error(f"Unknown WhatsApp provider: {provider}")
                return False
        except Exception as e:
            logger.error(f"Failed to send WhatsApp alert: {e}", exc_info=True)
            return False

    def _get_ssl_context(self):
        try:
            import certifi
            return ssl.create_default_context(cafile=certifi.where())
        except Exception:
            try:
                return ssl.create_default_context()
            except Exception:
                return ssl._create_unverified_context()

    @staticmethod
    def _parse_recipients(raw_phones) -> List[str]:
        """Parses comma, semicolon, or newline-separated recipient phone numbers."""
        if not raw_phones:
            return []
        if isinstance(raw_phones, list):
            items = raw_phones
        else:
            items = str(raw_phones).replace(";", ",").replace("\n", ",").split(",")
        cleaned = []
        for p in items:
            p_str = p.strip()
            if p_str:
                cleaned.append(p_str)
        return cleaned

    def _send_callmebot(self, config: Dict, message: str) -> bool:
        """
        Sends via CallMeBot API:
        GET https://api.callmebot.com/whatsapp.php?phone=[phone]&text=[text]&apikey=[apikey]
        Supports single or multiple comma-separated recipients.
        """
        recipients = self._parse_recipients(config.get("phone_number", ""))
        apikey = config.get("api_key", "").strip()

        if not recipients or not apikey:
            logger.warning("CallMeBot phone_number or api_key missing in config.")
            return False

        ctx = self._get_ssl_context()
        success_count = 0
        for p in recipients:
            phone = p.replace(" ", "").replace("-", "").replace("whatsapp:", "")
            params = urllib.parse.urlencode({
                "phone": phone,
                "text": message,
                "apikey": apikey
            })
            url = f"https://api.callmebot.com/whatsapp.php?{params}"

            req = urllib.request.Request(
                url,
                headers={"User-Agent": "CinemaGuardAI/2.0"}
            )
            try:
                with urllib.request.urlopen(req, timeout=12, context=ctx) as response:
                    res_body = response.read().decode("utf-8", errors="replace")
                    logger.info(f"CallMeBot WhatsApp dispatched to {phone}: HTTP {response.status} ({res_body[:60]})")
                    if response.status == 200:
                        success_count += 1
            except Exception as e:
                logger.error(f"CallMeBot WhatsApp to {phone} failed: {e}")

        return success_count > 0

    def _send_twilio(self, config: Dict, message: str, media_url: str) -> bool:
        """
        Sends via Twilio WhatsApp API with optional MediaUrl (attached photo)
        to ALL configured recipients simultaneously.
        """
        sid = config.get("twilio_account_sid")
        token = config.get("twilio_auth_token")
        from_num = config.get("twilio_from_number")
        recipients = self._parse_recipients(config.get("phone_number", ""))

        if not sid or not token or not recipients:
            logger.warning("Twilio credentials or recipient phone missing in config.")
            return False

        import base64
        auth_header = base64.b64encode(f"{sid}:{token}".encode("utf-8")).decode("ascii")
        is_private_ip = any(p in media_url for p in ["localhost", "127.0.0.1", "192.168.", "10.0.", "172.16."])
        ctx = self._get_ssl_context()
        success_count = 0

        for to_raw in recipients:
            clean_digits = to_raw.replace("whatsapp:", "").strip()
            to_num = f"whatsapp:{clean_digits}"

            url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
            data = {
                "From": from_num,
                "To": to_num,
                "Body": message
            }
            if media_url and not is_private_ip:
                data["MediaUrl"] = media_url

            encoded_data = urllib.parse.urlencode(data).encode("utf-8")
            req = urllib.request.Request(url, data=encoded_data, method="POST")
            req.add_header("Authorization", f"Basic {auth_header}")
            req.add_header("Content-Type", "application/x-www-form-urlencoded")

            try:
                with urllib.request.urlopen(req, timeout=12, context=ctx) as response:
                    body = response.read().decode("utf-8", errors="replace")
                    try:
                        res_json = json.loads(body)
                        msid = res_json.get("sid", "unknown")
                        status = res_json.get("status", "unknown")
                        logger.info(f"Twilio WhatsApp alert dispatched to {to_num}: HTTP {response.status} (SID: {msid}, Status: {status})")
                    except Exception:
                        logger.info(f"Twilio WhatsApp alert dispatched to {to_num}: HTTP {response.status}")
                    if response.status in [200, 201]:
                        success_count += 1
            except urllib.error.HTTPError as err:
                err_body = err.read().decode("utf-8", errors="replace")
                try:
                    err_json = json.loads(err_body)
                    err_code = err_json.get("code")
                    err_msg = err_json.get("message")
                    logger.error(f"Twilio WhatsApp to {to_num} HTTP {err.code} error (Twilio Code {err_code}): {err_msg}")
                except Exception:
                    logger.error(f"Twilio WhatsApp to {to_num} HTTP {err.code} error: {err_body[:100]}")
            except Exception as e:
                logger.error(f"Twilio WhatsApp to {to_num} connection error: {e}")

        # Direct SMS fallback for all recipients if twilio_sms_number configured
        if config.get("twilio_sms_number"):
            self._send_twilio_sms(config, message)

        return success_count > 0

    def _send_twilio_sms(self, config: Dict, message: str) -> bool:
        """Dispatches SMS directly to all user phones via dedicated Twilio number."""
        sid = config.get("twilio_account_sid")
        token = config.get("twilio_auth_token")
        from_num = config.get("twilio_sms_number")
        recipients = self._parse_recipients(config.get("phone_number", ""))

        if not sid or not token or not recipients or not from_num:
            return False

        # Format concise SMS summary
        clean_msg = message.replace("*", "").replace("━", "-")
        if len(clean_msg) > 300:
            clean_msg = clean_msg[:297] + "..."

        ctx = self._get_ssl_context()
        import base64
        auth_header = base64.b64encode(f"{sid}:{token}".encode("utf-8")).decode("ascii")
        success_count = 0

        for to_raw in recipients:
            to_num = to_raw.replace("whatsapp:", "").strip()
            url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
            data = {
                "From": from_num,
                "To": to_num,
                "Body": clean_msg
            }
            encoded_data = urllib.parse.urlencode(data).encode("utf-8")
            req = urllib.request.Request(url, data=encoded_data, method="POST")
            req.add_header("Authorization", f"Basic {auth_header}")
            req.add_header("Content-Type", "application/x-www-form-urlencoded")

            try:
                with urllib.request.urlopen(req, timeout=12, context=ctx) as response:
                    body = response.read().decode("utf-8", errors="replace")
                    try:
                        res_json = json.loads(body)
                        msid = res_json.get("sid", "unknown")
                        logger.info(f"Twilio Direct SMS delivered to {to_num}: HTTP {response.status} (SID: {msid})")
                    except Exception:
                        logger.info(f"Twilio Direct SMS delivered to {to_num}: HTTP {response.status}")
                    if response.status in [200, 201]:
                        success_count += 1
            except urllib.error.HTTPError as err:
                err_body = err.read().decode("utf-8", errors="replace")
                try:
                    err_json = json.loads(err_body)
                    err_code = err_json.get("code")
                    err_msg = err_json.get("message")
                    logger.error(f"Twilio Direct SMS to {to_num} HTTP {err.code} error (Twilio Code {err_code}): {err_msg}")
                except Exception:
                    logger.error(f"Twilio Direct SMS to {to_num} HTTP {err.code} error: {err_body[:100]}")
            except Exception as e:
                logger.warning(f"Twilio direct SMS to {to_num} delivery failed: {e}")

        return success_count > 0

    def _send_webhook(self, config: Dict, payload: Dict) -> bool:
        """Sends custom JSON payload to user's WhatsApp gateway or webhook endpoint."""
        url = config["webhook_url"]
        if not url:
            logger.warning("Webhook URL not configured for WhatsApp notification.")
            return False

        data_bytes = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data_bytes,
            headers={
                "Content-Type": "application/json",
                "User-Agent": "CinemaGuardAI-Surveillance/2.0"
            },
            method="POST"
        )
        ctx = self._get_ssl_context()
        with urllib.request.urlopen(req, timeout=10, context=ctx) as response:
            logger.info(f"Custom Webhook WhatsApp dispatched: HTTP {response.status}")
            return response.status in [200, 201, 202]

    def shutdown(self):
        self._executor.shutdown(wait=False)
