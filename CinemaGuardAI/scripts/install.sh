#!/usr/bin/env bash
# ==========================================================
#  CinemaGuard AI — Standalone Installer for Raspberry Pi 4
# ==========================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(dirname "$SCRIPT_DIR")"

echo "=========================================================="
echo "    CINEMAGUARD AI — RASPBERRY PI 4 EDGE INSTALLER"
echo "=========================================================="
echo "Installation Directory: ${APP_DIR}"
echo ""

# 1. Update APT packages and install native dependencies
echo "[1/6] Installing system prerequisites (CSI camera, v4l2, Python3)..."
if command -v apt-get &> /dev/null; then
    sudo apt-get update -y
    sudo apt-get install -y \
        python3 \
        python3-pip \
        python3-venv \
        python3-opencv \
        libcap-dev \
        libcamera-dev \
        libatlas-base-dev \
        v4l-utils
fi

# 2. Set up virtual environment (inheriting system packages for Picamera2)
echo "[2/6] Configuring Python virtual environment..."
cd "${APP_DIR}"
if [ ! -d "venv" ]; then
    python3 -m venv --system-site-packages venv
    echo "      Virtual environment created at ${APP_DIR}/venv"
fi
source venv/bin/activate

# 3. Upgrade pip and install lightweight edge dependencies
echo "[3/6] Installing required Python packages..."
pip install --upgrade pip
pip install -r requirements.txt

# 4. Verify directories
echo "[4/6] Creating runtime directories..."
mkdir -p logs evidence backups ai/models seats config

# 5. Initialize SQLite database
echo "[5/6] Initializing SQLite persistence layer..."
python3 -c "from database.db import DatabaseManager; db = DatabaseManager(); print('Database ready at', db.db_path)"

# 6. Run diagnostics
echo "[6/6] Executing hardware and model diagnostics..."
python3 scripts/diagnostics.py

echo ""
echo "=========================================================="
echo "  CINEMAGUARD AI INSTALLATION COMPLETED SUCCESSFULLY!"
echo "=========================================================="
echo "To start the system manually:"
echo "  source ${APP_DIR}/venv/bin/activate"
echo "  python3 ${APP_DIR}/main.py"
echo ""
echo "To install as a boot systemd service:"
echo "  sudo cp ${APP_DIR}/cinemaguard.service /etc/systemd/system/"
echo "  sudo systemctl daemon-reload"
echo "  sudo systemctl enable cinemaguard.service"
echo "  sudo systemctl start cinemaguard.service"
echo "=========================================================="
