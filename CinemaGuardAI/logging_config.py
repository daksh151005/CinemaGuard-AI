"""
CinemaGuard AI — Rotating Logging Subsystem
Configures separated rotating log files for system, AI, camera, ESP32, and events
ensuring SD card wear protection and zero log explosion.
"""

import logging
from logging.handlers import RotatingFileHandler
import os
from typing import Optional

try:
    from .config.loader import get_config
except (ImportError, ValueError):
    try:
        from config.loader import get_config
    except ImportError:
        from CinemaGuardAI.config.loader import get_config



def setup_logging(base_dir: Optional[str] = None) -> None:
    """Sets up unified rotating loggers for all CinemaGuard AI subsystems."""
    cfg = get_config(base_dir)
    log_dir = cfg.resolve_path(cfg.get("logging.log_dir", "logs"))
    os.makedirs(log_dir, exist_ok=True)

    max_bytes = cfg.get("logging.max_bytes", 5 * 1024 * 1024)  # 5 MB
    backup_count = cfg.get("logging.backup_count", 5)
    log_level_name = cfg.get("logging.log_level", "INFO").upper()
    log_level = getattr(logging, log_level_name, logging.INFO)

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] [%(name)s]: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # 1. Root logger / System logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    # Avoid duplicate handlers on re-init
    if not root_logger.handlers:
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        console_handler.setLevel(log_level)
        root_logger.addHandler(console_handler)

    system_log_file = os.path.join(log_dir, "system.log")
    system_handler = RotatingFileHandler(
        system_log_file, maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8"
    )
    system_handler.setFormatter(formatter)
    system_handler.setLevel(log_level)
    root_logger.addHandler(system_handler)

    # Helper to wire dedicated subsystem loggers
    def _configure_subsystem(logger_name: str, filename: str):
        sub_logger = logging.getLogger(logger_name)
        sub_logger.setLevel(log_level)
        file_path = os.path.join(log_dir, filename)
        handler = RotatingFileHandler(
            file_path, maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8"
        )
        handler.setFormatter(formatter)
        handler.setLevel(log_level)
        sub_logger.addHandler(handler)
        # Keep propagating to system.log and console
        sub_logger.propagate = True
        return sub_logger

    _configure_subsystem("cinemaguard.ai", "ai.log")
    _configure_subsystem("cinemaguard.camera", "camera.log")
    _configure_subsystem("cinemaguard.esp32", "esp32.log")
    _configure_subsystem("cinemaguard.events", "events.log")

    logging.getLogger("cinemaguard.system").info(
        f"Rotating logging initialized at {log_dir} (Max: {max_bytes//(1024*1024)}MB x {backup_count} backups)"
    )
