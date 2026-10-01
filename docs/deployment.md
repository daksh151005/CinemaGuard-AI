# CinemaGuard AI — Deployment & Systemd Service Guide

## 1. Quick Deployment to Raspberry Pi
To transfer and synchronize all application modules, trained models, firmware, and documentation to the Raspberry Pi:
```bash
python3 scripts/deploy_with_password.py
```
*(Or `./scripts/deploy_to_pi.sh cinemaguardai 192.168.1.23`)*

## 2. Boot Service Installation (systemd)
On the Raspberry Pi:
```bash
cd /home/cinemaguardai/CinemaGuardAI

# Copy systemd unit file
sudo cp cinemaguard.service /etc/systemd/system/

# Reload systemd daemon
sudo systemctl daemon-reload

# Enable service on boot
sudo systemctl enable cinemaguard.service

# Start service immediately
sudo systemctl start cinemaguard.service

# Inspect live status
sudo systemctl status cinemaguard.service
```

## 3. Viewing Live System Logs
```bash
journalctl -u cinemaguard.service -f
```
Or view the rotating application logs:
```bash
tail -f /home/cinemaguardai/CinemaGuardAI/logs/system.log
tail -f /home/cinemaguardai/CinemaGuardAI/logs/ai.log
```
