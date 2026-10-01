import sys
import time
import pexpect

HOST = "192.168.1.23"
USER = "cinemaguardai"
PASSWORD = "Sdr@3232"

print(f"Connecting to {USER}@{HOST}...")
child = pexpect.spawn(f"ssh -o StrictHostKeyChecking=no {USER}@{HOST}", timeout=20)
idx = child.expect(["password:", "Password:", pexpect.TIMEOUT, pexpect.EOF])
if idx in [0, 1]:
    child.sendline(PASSWORD)
    child.expect(["\\$", "#", ">"])
    print("SSH authentication successful!")
else:
    print("Did not receive password prompt:", child.before.decode())
    sys.exit(1)

def run_cmd(cmd):
    print(f"\n--- Running: {cmd} ---")
    child.sendline(cmd)
    child.expect(["\\$", "#"])
    out = child.before.decode("utf-8", errors="ignore")
    print(out)
    return out

# 1. Kill any hung nano or camera processes
run_cmd("killall -9 nano 2>/dev/null || true")
run_cmd("sudo pkill -9 -f 'python3|rpicam' 2>/dev/null || true")

# 2. Add user to video, render, dialout groups
run_cmd(f"echo '{PASSWORD}' | sudo -S usermod -aG video,render,dialout {USER}")

# 3. Fix cmdline.txt with cma=384M
run_cmd(f"echo '{PASSWORD}' | sudo -S sed -i 's/ cma=[^ ]*//g' /boot/firmware/cmdline.txt")
run_cmd(f"echo '{PASSWORD}' | sudo -S sed -i 's/$/ cma=384M/' /boot/firmware/cmdline.txt")
run_cmd("cat /boot/firmware/cmdline.txt")

# 4. Check user groups
run_cmd("id")

print("\nDone configuring Pi! Ready to reboot or test.")
child.close()
