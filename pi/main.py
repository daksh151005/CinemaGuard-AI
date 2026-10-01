#!/usr/bin/env python3
"""
CinemaGuard AI — Main System Entrypoint
Starts the unified surveillance pipeline (Camera + AI + Seat Mapping + Evidence + Dashboard).
"""

import os
import sys

# Ensure current directory is on PYTHONPATH
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from camera.stream import main

if __name__ == "__main__":
    main()
