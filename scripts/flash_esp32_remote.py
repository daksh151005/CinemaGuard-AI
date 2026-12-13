#!/usr/bin/env python3
import time
import os
import pexpect

HOST = os.environ.get("PI_HOST", "10.6.18.133")
USER = "cinemaguardai"
PASSWORD = "Sdr@3232"

def run_ssh(cmd, timeout=30):
    ssh_cmd = f"ssh -o StrictHostKeyChecking=accept-new {USER}@{HOST} \"{cmd}\""
    child = pexpect.spawn(ssh_cmd, timeout=timeout)
    idx = child.expect(["password:", "Password:", pexpect.TIMEOUT, pexpect.EOF])
    if idx in [0, 1]:
        child.sendline(PASSWORD)
        child.expect(pexpect.EOF)
        return child.before.decode("utf-8", errors="replace")
    return ""

def run_scp(local_file, remote_dest, timeout=30):
    scp_cmd = f"scp -o StrictHostKeyChecking=accept-new {local_file} {USER}@{HOST}:{remote_dest}"
    child = pexpect.spawn(scp_cmd, timeout=timeout)
    idx = child.expect(["password:", "Password:", pexpect.TIMEOUT, pexpect.EOF])
    if idx in [0, 1]:
        child.sendline(PASSWORD)
        child.expect(pexpect.EOF)
        return child.before.decode("utf-8", errors="replace")
    return ""

if __name__ == "__main__":
    print("1. Creating build directory on Raspberry Pi...")
    run_ssh("mkdir -p /home/cinemaguardai/esp32_firmware/build")

    print("2. Uploading fresh binaries to Raspberry Pi...")
    files = [
        "esp32_firmware/build/CinemaGuardESP32.ino.bin",
        "esp32_firmware/build/CinemaGuardESP32.ino.bootloader.bin",
        "esp32_firmware/build/CinemaGuardESP32.ino.partitions.bin"
    ]
    for f in files:
        print(f"Uploading {f}...")
        res = run_scp(f, "/home/cinemaguardai/esp32_firmware/build/")
        print(res.strip() if res else "Done")

    print("3. Stopping running main.py on Pi to free /dev/ttyUSB0...")
    run_ssh("pkill -9 -f main.py || true")
    time.sleep(2)

    print("4. Erasing entire ESP32 flash to remove stale partitions & corrupted states...")
    erase_cmd = "python3 -m esptool --chip esp32 --port /dev/ttyUSB0 --baud 115200 --no-stub erase_flash"
    erase_out = run_ssh(erase_cmd, timeout=60)
    print("Erase Output:\n", erase_out)

    print("5. Flashing ESP32 via esptool.py on Raspberry Pi...")
    flash_cmd = (
        "python3 -m esptool --chip esp32 --port /dev/ttyUSB0 --baud 115200 --no-stub "
        "--before default_reset --after hard_reset write_flash -z "
        "0x1000 /home/cinemaguardai/esp32_firmware/build/CinemaGuardESP32.ino.bootloader.bin "
        "0x8000 /home/cinemaguardai/esp32_firmware/build/CinemaGuardESP32.ino.partitions.bin "
        "0x10000 /home/cinemaguardai/esp32_firmware/build/CinemaGuardESP32.ino.bin"
    )
    flash_out = run_ssh(flash_cmd, timeout=120)
    print("Flash Output:\n", flash_out)

    print("6. Restarting CinemaGuard AI on Pi...")
    run_ssh("cd /home/cinemaguardai/CinemaGuardAI && (nohup python3 main.py > logs/system_run.log 2>&1 < /dev/null &)")
    time.sleep(3)

    print("7. Verifying CinemaGuard AI process...")
    proc_out = run_ssh("ps aux | grep main.py | grep -v grep")
    print(proc_out)

    print("8. Checking log output...")
    logs = run_ssh("tail -n 25 /home/cinemaguardai/CinemaGuardAI/logs/system_run.log")
    print(logs)
