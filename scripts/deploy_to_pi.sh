#!/usr/bin/env bash
# ==============================================================================
# CinemaGuard AI — Comprehensive Synchronization & Deployment to Raspberry Pi 4
# ==============================================================================
set -e

PI_USER="${1:-cinemaguardai}"
PI_HOST="${2:-${PI_HOST:-10.6.18.133}}"
PI_DIR="${3:-/home/cinemaguardai/CinemaGuardAI}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE_ROOT="$(dirname "$SCRIPT_DIR")"
SOURCE_DIR="${WORKSPACE_ROOT}/CinemaGuardAI"

echo "=========================================================="
echo "    CINEMAGUARD AI — RASPBERRY PI DEPLOYMENT SYNC"
echo "=========================================================="
echo "Source: ${SOURCE_DIR}"
echo "Target: ${PI_USER}@${PI_HOST}:${PI_DIR}"
echo "=========================================================="
echo ""

# 1. Connectivity Check
echo "[1/5] Checking network reachability to ${PI_HOST}..."
if ! ping -c 1 -W 2 "${PI_HOST}" > /dev/null 2>&1; then
    echo "[!] Warning: Raspberry Pi at ${PI_HOST} did not respond to ping."
    echo "    Attempting SSH handshake check..."
    if ! ssh -o ConnectTimeout=3 -o BatchMode=yes "${PI_USER}@${PI_HOST}" exit 2>/dev/null; then
        echo "[ERROR] Cannot reach Raspberry Pi at ${PI_HOST}."
        echo "        Please check that:"
        echo "        1. Raspberry Pi is powered on."
        echo "        2. Pi and this computer are connected to the same local network."
        echo "        3. IP address is correct. Usage: ./scripts/deploy_to_pi.sh <user> <ip_address>"
        exit 1
    fi
fi
echo "      Network reachability confirmed."

# 2. Remote Directory Setup
echo "[2/5] Preparing target directory structure on Raspberry Pi..."
ssh -o StrictHostKeyChecking=accept-new "${PI_USER}@${PI_HOST}" \
    "mkdir -p ${PI_DIR}/{config,camera,ai/models,seats,evidence,alerts,esp32,dashboard/{templates,static},database/migrations,logs,tests,scripts,demo}"

# 3. Synchronize Full Codebase (excluding git/pycache)
echo "[3/5] Synchronizing CinemaGuard AI core application..."
rsync -avz --progress -e "ssh -o StrictHostKeyChecking=accept-new" \
    --exclude '__pycache__' \
    --exclude '*.pyc' \
    --exclude '.DS_Store' \
    --exclude 'venv' \
    "${SOURCE_DIR}/" "${PI_USER}@${PI_HOST}:${PI_DIR}/"

# 4. Synchronize Firmware & Documentation
echo "[4/5] Synchronizing ESP32 firmware & documentation..."
ssh -o StrictHostKeyChecking=accept-new "${PI_USER}@${PI_HOST}" "mkdir -p /home/${PI_USER}/esp32_firmware /home/${PI_USER}/docs"
rsync -avz -e "ssh -o StrictHostKeyChecking=accept-new" "${WORKSPACE_ROOT}/esp32_firmware/" "${PI_USER}@${PI_HOST}:/home/${PI_USER}/esp32_firmware/"
rsync -avz -e "ssh -o StrictHostKeyChecking=accept-new" "${WORKSPACE_ROOT}/docs/" "${PI_USER}@${PI_HOST}:/home/${PI_USER}/docs/"

# 5. Fix permissions on remote scripts
echo "[5/5] Ensuring remote execution permissions..."
ssh -o StrictHostKeyChecking=accept-new "${PI_USER}@${PI_HOST}" "chmod +x ${PI_DIR}/main.py ${PI_DIR}/scripts/*.py ${PI_DIR}/scripts/*.sh"

echo ""
echo "=========================================================="
echo "        DEPLOYMENT & SYNC COMPLETED SUCCESSFULLY!"
echo "=========================================================="
echo "To start CinemaGuard AI on your Raspberry Pi:"
echo "  ssh ${PI_USER}@${PI_HOST}"
echo "  cd ${PI_DIR}"
echo "  ./scripts/install.sh       # (First-time setup only)"
echo "  python3 main.py"
echo ""
echo "Then access the live surveillance dashboard at:"
echo "  http://${PI_HOST}:8080"
echo "=========================================================="
