#!/usr/bin/env python3
import os
import time
import pexpect

HOST = os.environ.get("PI_HOST", "10.6.18.133")
USER = "cinemaguardai"
PASSWORD = "Sdr@3232"

def run_ssh(cmd, timeout=15):
    ssh_cmd = f"ssh -o StrictHostKeyChecking=accept-new {USER}@{HOST} \"{cmd}\""
    child = pexpect.spawn(ssh_cmd, timeout=timeout)
    idx = child.expect(["password:", "Password:", pexpect.TIMEOUT, pexpect.EOF])
    if idx in [0, 1]:
        child.sendline(PASSWORD)
        child.expect(pexpect.EOF)
        return child.before.decode("utf-8", errors="replace")
    return ""

if __name__ == "__main__":
    print("1. Terminating existing main.py...")
    run_ssh("pkill -9 -f main.py || true")
    time.sleep(2)

    print("2. Starting CinemaGuard AI in background...")
    # Redirect stdin, stdout, and stderr so SSH channel closes cleanly
    run_ssh("cd /home/cinemaguardai/CinemaGuardAI && (nohup python3 main.py > logs/system_run.log 2>&1 < /dev/null &)")
    time.sleep(3)

    print("3. Checking process status...")
    out = run_ssh("ps aux | grep main.py | grep -v grep")
    print("Process check:\n", out)

    print("4. Checking initial system log...")
    logs = run_ssh("tail -n 20 /home/cinemaguardai/CinemaGuardAI/logs/system_run.log")
    print("System run log:\n", logs)
