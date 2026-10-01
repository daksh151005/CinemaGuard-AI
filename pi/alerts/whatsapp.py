"""
CinemaGuard AI — WhatsApp Alert Dispatcher
Sends instant real-time WhatsApp alerts when suspicious recording devices are detected.

Supported Providers:
1. CallMeBot (Free, zero-setup, widely used for Raspberry Pi / IoT)
   - Setup: Send 'I allow callmebot to send me messages' to +34 644 44 22 22 on WhatsApp.
   - You get an instant API key.
2. Twilio WhatsApp API (Industry standard)
3. Custom Webhook (Generic JSON POST)
4. Mock Mode (Logs alert when disabled or unconfigured)

Key Design Features:
- Non-blocking: Network dispatch runs in a background thread so the video stream never freezes.
- Anti-Spam Cooldown: Prevents sending repeated messages for the same seat/event within a cooldown window.
"""

import json
import logging
import os
import threading
import time
import urllib.parse
import urllib.request
import ssl
from typing import Dict, Optional

logger = logging.getLogger("cinemaguard.alerts.whatsapp")


class WhatsAppAlertService:
    """Manages WhatsApp notifications for anti-piracy detections."""

    def __init__(self, config_path: Optional[str] = None):
        if config_path is None:
            config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config", "whatsapp_config.json")
        self.config_path = config_path
        self.config: Dict = {}
        self.last_sent_by_seat: Dict[str, float] = {}
        self._lock = threading.Lock()
        self.load_config()

    def load_config(self) -> None:
        """Loads WhatsApp credentials and provider configuration."""
        if not os.path.exists(self.config_path):
            # Create default configuration template
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            default_config = {
                "enabled": False,
                "provider": "callmebot",  # options: 'callmebot', 'twilio', 'webhook'
                "phone_number": "+91XXXXXXXXXX",
                "api_key": "YOUR_CALLMEBOT_APIKEY",
                "cooldown_seconds": 60,
                "twilio": {
                    "account_sid": "",
                    "auth_token": "",
                    "from_number": "whatsapp:+14155238886"
                },
                "webhook_url": ""
            }
            try:
                with open(self.config_path, "w") as f:
                    json.dump(default_config, f, indent=2)
                logger.info(f"Created default WhatsApp config at {self.config_path}")
            except Exception as e:
                logger.error(f"Failed to create default config: {e}")
            self.config = default_config
            return

        try:
            with open(self.config_path, "r") as f:
                self.config = json.load(f)
            logger.info(f"Loaded WhatsApp config (enabled={self.config.get('enabled', False)}, provider={self.config.get('provider')})")
        except Exception as e:
            logger.error(f"Error loading WhatsApp config: {e}")
            self.config = {"enabled": False}

    def save_config(self, new_config: Dict) -> bool:
        """Saves updated WhatsApp configuration."""
        try:
            self.config.update(new_config)
            with open(self.config_path, "w") as f:
                json.dump(self.config, f, indent=2)
            logger.info("Updated WhatsApp config successfully.")
            return True
        except Exception as e:
            logger.error(f"Failed to save WhatsApp config: {e}")
            return False

    def send_alert_async(self, seat: str, device: str, confidence: float, timestamp: Optional[str] = None) -> bool:
        """
        Dispatches alert asynchronously in a background worker thread.
        Does not block the camera capture or AI inference loops.
        """
        now = time.time()
        cooldown = float(self.config.get("cooldown_seconds", 60))

        with self._lock:
            last_time = self.last_sent_by_seat.get(seat, 0.0)
            if (now - last_time) < cooldown:
                # Under cooldown window
                logger.debug(f"WhatsApp alert for Seat {seat} suppressed (cooldown active: {int(cooldown - (now - last_time))}s left)")
                return False
            self.last_sent_by_seat[seat] = now

        # Launch dispatch thread
        t = threading.Thread(
            target=self._dispatch_worker,
            args=(seat, device, confidence, timestamp),
            daemon=True,
            name=f"WhatsAppAlert-{seat}"
        )
        t.start()
        return True

    def _dispatch_worker(self, seat: str, device: str, confidence: float, timestamp: Optional[str] = None) -> None:
        """Worker thread executing the HTTP API call."""
        if timestamp is None:
            timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

        msg_body = (
            f"🚨 *CINEMAGUARD AI — PIRACY ALERT* 🚨\n\n"
            f"📍 *Seat Identified:* {seat}\n"
            f"📱 *Device:* {device.upper()}\n"
            f"🎯 *Confidence:* {confidence * 100:.1f}%\n"
            f"⏰ *Timestamp:* {timestamp}\n\n"
            f"⚠️ *Unauthorized recording detected inside cinema hall.* Please dispatch auditorium security."
        )

        enabled = self.config.get("enabled", False)
        provider = self.config.get("provider", "callmebot").lower()

        if not enabled:
            logger.info(f"[SIMULATED WHATSAPP ALERT] (Enable in config/whatsapp_config.json)\n{msg_body}")
            return

        try:
            if provider == "callmebot":
                self._send_callmebot(msg_body)
            elif provider == "twilio":
                self._send_twilio(msg_body)
            elif provider == "webhook":
                self._send_webhook(seat, device, confidence, timestamp, msg_body)
            else:
                logger.warning(f"Unknown WhatsApp provider: {provider}")
        except Exception as e:
            logger.error(f"Failed to dispatch WhatsApp alert via {provider}: {e}")

    def _send_callmebot(self, message: str) -> None:
        """Sends message via CallMeBot API (HTTP GET)."""
        phone = self.config.get("phone_number", "").strip().replace(" ", "").replace("+", "")
        apikey = self.config.get("api_key", "").strip()

        if not phone or not apikey or "XXXXX" in phone or "YOUR_" in apikey:
            logger.warning("CallMeBot credentials incomplete. Please set 'phone_number' and 'api_key' in config/whatsapp_config.json")
            return

        encoded_text = urllib.parse.quote(message)
        url = f"https://api.callmebot.com/whatsapp.php?phone={phone}&text={encoded_text}&apikey={apikey}"

        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

        req = urllib.request.Request(url, headers={"User-Agent": "CinemaGuardAI/1.0"})
        with urllib.request.urlopen(req, context=ctx, timeout=8) as resp:
            status = resp.status
            resp_text = resp.read().decode("utf-8", errors="ignore")
            logger.info(f"WhatsApp alert delivered via CallMeBot (status {status}): {resp_text[:100]}")

    def _send_twilio(self, message: str) -> None:
        """Sends message via Twilio WhatsApp API (HTTP POST)."""
        import base64

        tw_conf = self.config.get("twilio", {})
        sid = tw_conf.get("account_sid", "").strip()
        token = tw_conf.get("auth_token", "").strip()
        from_num = tw_conf.get("from_number", "whatsapp:+14155238886").strip()
        to_num = self.config.get("phone_number", "").strip()

        if not to_num.startswith("whatsapp:"):
            to_num = f"whatsapp:{to_num}"

        if not sid or not token:
            logger.warning("Twilio credentials missing. Please set account_sid and auth_token in config.")
            return

        url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
        payload_dict = {
            "From": from_num,
            "To": to_num,
        }
        content_sid = tw_conf.get("content_sid", "").strip()
        if content_sid:
            payload_dict["ContentSid"] = content_sid
            cvars = tw_conf.get("content_variables")
            if cvars:
                payload_dict["ContentVariables"] = json.dumps(cvars)
        else:
            payload_dict["Body"] = message

        data = urllib.parse.urlencode(payload_dict).encode("utf-8")

        auth_str = f"{sid}:{token}"
        b64_auth = base64.b64encode(auth_str.encode("utf-8")).decode("utf-8")

        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Authorization": f"Basic {b64_auth}",
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": "CinemaGuardAI/1.0"
            },
            method="POST"
        )
        try:
            with urllib.request.urlopen(req, context=ctx, timeout=10) as resp:
                resp_data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                sid_out = resp_data.get("sid", "N/A")
                status_out = resp_data.get("status", "sent")
                logger.info(f"WhatsApp alert delivered via Twilio (SID: {sid_out}, status: {status_out})")
        except urllib.error.HTTPError as he:
            err_text = he.read().decode("utf-8", errors="ignore")
            logger.error(f"Twilio API HTTP {he.code} Error: {err_text}")
            raise RuntimeError(f"Twilio Error ({he.code}): {err_text}")

    def _send_webhook(self, seat: str, device: str, confidence: float, timestamp: str, message: str) -> None:
        """Sends alert payload to a custom HTTP webhook URL."""
        webhook_url = self.config.get("webhook_url", "").strip()
        if not webhook_url:
            logger.warning("Webhook URL is empty in config.")
            return

        payload = json.dumps({
            "event": "CINEMAGUARD_ALERT",
            "seat": seat,
            "device": device,
            "confidence": confidence,
            "timestamp": timestamp,
            "message": message
        }).encode("utf-8")

        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

        req = urllib.request.Request(
            webhook_url,
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": "CinemaGuardAI/1.0"},
            method="POST"
        )
        with urllib.request.urlopen(req, context=ctx, timeout=8) as resp:
            logger.info(f"WhatsApp alert payload sent to Webhook (status {resp.status})")
