# CinemaGuard AI — ESP32 Serial Protocol Specification

## 1. Physical Layer
- **Medium**: USB Serial (CDC/ACM or CP2102/CH340 UART bridge).
- **Baud Rate**: 115200 bps
- **Framing**: JSON Lines (`\n` line delimited).

## 2. Inbound Messages (Raspberry Pi -> ESP32)

### System State Transition
```json
{"type": "system", "state": "READY"}
```
*Valid states: `READY`, `MONITORING`, `DETECTION_CANDIDATE`, `ALERT`, `RESETTING`, `COMMUNICATION_LOST`*

### Confirmed Threat Alert
```json
{
  "type": "alert",
  "event_id": "CG-000001",
  "device": "cell_phone",
  "seat": "B12",
  "confidence": 0.91
}
```

### Operator System Reset
```json
{"type": "reset"}
```

### Heartbeat
```json
{"type": "heartbeat"}
```

---

## 3. Outbound Messages (ESP32 -> Raspberry Pi)

### Hardware Status
```json
{"type": "status", "state": "READY"}
```

### Physical Tactile Button Event
```json
{"type": "button", "button": "TEST"}
```
```json
{"type": "button", "button": "RESET"}
```

### Hardware Heartbeat Echo
```json
{"type": "heartbeat"}
```

### Hardware Diagnostic Error
```json
{"type": "error", "code": "DISPLAY_INIT_PARTIAL"}
```

---

## 4. Watchdog & Auto-Silence Safeguards
- If no heartbeat is received from the Pi within 6000ms, the ESP32 enters `STATE_COMMUNICATION_LOST`.
- The audible buzzer automatically cuts off after 15 seconds to prevent acoustic hazard in case of communication drop or software lock.
