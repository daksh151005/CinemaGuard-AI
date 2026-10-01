"""
CinemaGuard AI — Roboflow Workflow Phone Verifier
Integrates Roboflow Serverless Workflow (general-segmentation-api)
for high-precision secondary validation of candidate piracy threats.
"""

import base64
import json
import logging
import os
from typing import Dict, List, Optional, Tuple
import cv2
import numpy as np

try:
    from ..config.loader import get_config
except (ImportError, ValueError):
    try:
        from config.loader import get_config
    except ImportError:
        from CinemaGuardAI.config.loader import get_config

logger = logging.getLogger("cinemaguard.ai.roboflow")


class RoboflowVerifier:
    """Invokes Roboflow Serverless Workflow for high-accuracy candidate verification."""

    def __init__(self, cfg=None):
        self.cfg = cfg or get_config()
        self._client = None
        self._init_client()

    def get_config(self) -> Dict:
        return {
            "enabled": self.cfg.get("ai.roboflow.enabled", False),
            "api_key": self.cfg.get("ai.roboflow.api_key", ""),
            "workspace": self.cfg.get("ai.roboflow.workspace", ""),
            "workflow_id": self.cfg.get("ai.roboflow.workflow_id", "general-segmentation-api"),
            "classes": self.cfg.get("ai.roboflow.classes", "phone-qaR7"),
            "api_url": self.cfg.get("ai.roboflow.api_url", "https://serverless.roboflow.com")
        }

    def _init_client(self):
        config = self.get_config()
        if not config["enabled"] or not config["api_key"]:
            return

        try:
            from inference_sdk import InferenceHTTPClient, InferenceConfiguration
            self._client = InferenceHTTPClient(
                api_url=config["api_url"],
                api_key=config["api_key"]
            ).configure(InferenceConfiguration(
                api_key_transport="header"
            ))
            logger.info("Initialized Roboflow InferenceHTTPClient.")
        except Exception as e:
            logger.warning(f"Could not load inference_sdk: {e}")
            self._client = None

    def verify_frame(self, frame: np.ndarray) -> Tuple[bool, float, str, List[Dict]]:
        """
        Sends frame to Roboflow workflow.
        Returns:
            (is_phone_detected: bool, max_confidence: float, detected_view: str, predictions: list)
        """
        config = self.get_config()
        if not config["enabled"] or not config["api_key"] or not config["workspace"]:
            return False, 0.0, "Roboflow disabled/unconfigured", []

        if self._client is None:
            self._init_client()

        if self._client is None:
            return False, 0.0, "Roboflow client unavailable", []

        try:
            result = self._client.run_workflow(
                workspace_name=config["workspace"],
                workflow_id=config["workflow_id"],
                images={"image": frame},
                parameters={"classes": config["classes"]},
                use_cache=True
            )

            if not result or len(result) == 0:
                return False, 0.0, "no_detection", []

            res = result[0]
            preds_data = res.get("predictions", {})
            pred_list = preds_data.get("predictions", [])

            best_conf = 0.0
            best_class = "none"
            for p in pred_list:
                cname = p.get("class", "phone")
                conf = float(p.get("confidence", 0.0))
                if conf > best_conf:
                    best_conf = conf
                    best_class = cname

            is_phone = (best_conf >= 0.40)
            logger.info(f"Roboflow verification: detected={is_phone}, conf={best_conf:.3f}, class={best_class}")
            return is_phone, best_conf, best_class, pred_list

        except Exception as e:
            logger.error(f"Roboflow API call failed: {e}")
            return False, 0.0, str(e), []
