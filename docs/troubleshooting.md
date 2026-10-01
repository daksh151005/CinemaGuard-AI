# CinemaGuard AI — Diagnostic & Troubleshooting Guide

## 1. Diagnostics Tool
Always run the built-in diagnostic tool first:
```bash
python3 scripts/diagnostics.py
```

## 2. Common Issues & Solutions

### A. "Pipeline handler in use by another process" / Camera contention
- **Cause**: Multiple processes trying to independently initialize Picamera2 or stale libcamera process running.
- **Solution**: 
  1. CinemaGuard AI uses a strict singleton `CameraManager` process. Never launch duplicate instances.
  2. Kill any stale processes:
     ```bash
     sudo pkill -9 -f 'python3|rpicam|libcamera'
     ```

### B. ESP32 Connection Drops (`COMMUNICATION_LOST`)
- **Cause**: Loose USB cable or power brownout on Raspberry Pi USB ports.
- **Solution**:
  1. The software automatically probes `/dev/ttyUSB*` and `/dev/ttyACM*` every 3 seconds to auto-reconnect.
  2. Verify dmesg on the Pi: `dmesg | grep -i tty`.
  3. Ensure Raspberry Pi power supply delivers a steady 5.1V @ 3.0A (official Pi power supply recommended).

### C. Low-Light False Alarms
- **Cause**: Transient reflections from cinema screen.
- **Solution**:
  1. Increase `confirmation_frames` to 4 or 5 in `config/ai.yaml`.
  2. Adjust `confidence_threshold` to 0.60.
  3. Ensure `enhance_low_light: true` is active for CLAHE equalization.

### D. Buzzer Continuously Sounding
- **Safeguard**: Hardware firmware automatically enforces a 15-second cutoff (`BUZZER_AUTO_CUTOFF_MS`).
- Press the physical **RESET** button (GPIO 26) or click **RESET** in the dashboard.
