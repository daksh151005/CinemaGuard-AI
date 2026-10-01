#!/usr/bin/env python3
"""
CinemaGuard AI — Standalone Diagnostics Runner
CLI tool to test all hardware, AI model, database, and serial prerequisites.
Usage: python scripts/diagnostics.py
"""

import os
import sys

# Ensure CinemaGuardAI is in sys.path
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from config.loader import get_config
from camera.diagnostics import run_full_diagnostics


def main():
    cfg = get_config(PROJECT_ROOT)
    results = run_full_diagnostics(PROJECT_ROOT, cfg)

    print("\nCinemaGuard AI Diagnostics")
    print("==========================")

    all_critical_ok = True
    critical_components = ["Python", "OpenCV", "Active Model", "Database", "Storage"]

    for item, (status, detail) in results.items():
        tag = "OK" if status else "FAIL"
        if item in ["OLED", "TFT"]:
            tag = "ESP32" if item == "TFT" else "Pi does not directly control"
            print(f"{item:<14}: {tag}")
        else:
            if not status and item in critical_components:
                all_critical_ok = False
            print(f"{item:<14}: {tag:<4} ({detail})")

    print("--------------------------")
    if all_critical_ok:
        print("SYSTEM STATUS : READY (Core systems nominal)\n")
        return 0
    else:
        print("SYSTEM STATUS : DEGRADED (Inspect failed components above)\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
