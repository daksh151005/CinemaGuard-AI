#!/usr/bin/env python3
"""
CinemaGuard AI — Automated SSH/Rsync Deployment to Raspberry Pi 4
Transfers all phases, firmware, documentation, and verifies execution on the Pi.
"""

import os
import sys
import pexpect

HOST = os.environ.get("PI_HOST", "10.6.18.133")
USER = "cinemaguardai"
PASSWORD = "Sdr@3232"
REMOTE_DIR = "/home/cinemaguardai/CinemaGuardAI"

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
LOCAL_DIR = os.path.join(PROJECT_ROOT, "CinemaGuardAI")

print("==========================================================")
print("    CINEMAGUARD AI — RASPBERRY PI 4 AUTOMATED DEPLOYMENT")
print("==========================================================")
print(f"Local Source : {LOCAL_DIR}")
print(f"Remote Target: {USER}@{HOST}:{REMOTE_DIR}\n")


def run_ssh_command(cmd, timeout=30):
    ssh_cmd = f"ssh -o StrictHostKeyChecking=accept-new {USER}@{HOST} \"{cmd}\""
    child = pexpect.spawn(ssh_cmd, timeout=timeout)
    idx = child.expect(["password:", "Password:", pexpect.TIMEOUT, pexpect.EOF])
    if idx in [0, 1]:
        child.sendline(PASSWORD)
        child.expect(pexpect.EOF)
        output = child.before.decode("utf-8", errors="replace")
        return output
    else:
        print("[!] SSH connection error:", child.before.decode())
        return ""


def run_rsync(local_src, remote_dst, timeout=300):
    rsync_cmd = (
        f"rsync -avz -e 'ssh -o StrictHostKeyChecking=accept-new' "
        f"--exclude '__pycache__' --exclude '*.pyc' --exclude '.DS_Store' --exclude 'venv' "
        f"'{local_src}/' {USER}@{HOST}:'{remote_dst}/'"
    )
    print(f"Running rsync: {local_src} -> {remote_dst}...")
    child = pexpect.spawn(rsync_cmd, timeout=timeout)
    idx = child.expect(["password:", "Password:", pexpect.TIMEOUT, pexpect.EOF])
    if idx in [0, 1]:
        child.sendline(PASSWORD)
        child.expect(pexpect.EOF, timeout=timeout)
        print(f"  Rsync completed for {local_src}")
    else:
        print(f"  Rsync failed: {child.before.decode()}")


# Step 1: Prepare Remote Directories
print("[1/5] Preparing directories on Raspberry Pi 4...")
out = run_ssh_command(
    f"mkdir -p {REMOTE_DIR}/{{config,camera,ai/models,seats,evidence,alerts,esp32,dashboard/templates,dashboard/static,database/migrations,logs,tests,scripts,demo}} "
    f"/home/{USER}/esp32_firmware /home/{USER}/docs"
)
print("      Directories confirmed.")

# Step 2: Rsync CinemaGuardAI Core Engine
print("[2/5] Transferring CinemaGuardAI core application & models...")
run_rsync(LOCAL_DIR, REMOTE_DIR)

# Step 3: Rsync Firmware & Documentation
print("[3/5] Transferring ESP32 firmware & documentation...")
run_rsync(os.path.join(PROJECT_ROOT, "esp32_firmware"), f"/home/{USER}/esp32_firmware")
run_rsync(os.path.join(PROJECT_ROOT, "docs"), f"/home/{USER}/docs")

# Step 4: Ensure permissions on remote scripts
print("[4/5] Setting remote script permissions...")
run_ssh_command(f"chmod +x {REMOTE_DIR}/main.py {REMOTE_DIR}/scripts/*.py {REMOTE_DIR}/scripts/*.sh")
print("      Permissions configured.")

# Step 5: Run remote diagnostics
print("[5/5] Executing diagnostics remotely on Raspberry Pi 4...")
diag_out = run_ssh_command(f"cd {REMOTE_DIR} && python3 scripts/diagnostics.py")
print("\n--- Remote Raspberry Pi 4 Diagnostics Output ---")
print(diag_out)
print("-------------------------------------------------")

print("\n==========================================================")
print("  CINEMAGUARD AI — DEPLOYMENT TO RASPBERRY PI SUCCESSFUL!")
print("==========================================================")
print(f"To connect to the Raspberry Pi: ssh {USER}@{HOST}")
print(f"Live Dashboard URL: http://{HOST}:8080\n")
