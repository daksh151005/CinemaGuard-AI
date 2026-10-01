# CinemaGuard AI — Changelog

All notable changes to the CinemaGuard AI edge anti-piracy surveillance system are documented in this file.

## [Phase 1] - 2026-09-26
### Added
- Standardized directory layout under `CinemaGuardAI/` respecting Section 17 of the Master Build Specification.
- Master and modular YAML configuration system (`config/config.yaml`, `camera.yaml`, `ai.yaml`, `seats.yaml`, `esp32.yaml`).
- Config loader (`config/loader.py`) with dot-notation lookup and relative path resolution.
- Model registry (`ai/models/model_registry.json`) registering both `cinemaguard_best.onnx` (Custom Cinema Model) and `yolov8n.onnx` (COCO POC Model).
- Multi-channel rotating logging architecture (`logging_config.py`) writing to `logs/system.log`, `ai.log`, `camera.log`, `esp32.log`, and `events.log` with 5MB rotation caps to prevent SD card exhaustion.
- Standalone hardware/software diagnostics tool (`camera/diagnostics.py` & `scripts/diagnostics.py`) with strict, non-faked status verification.
- Phase 1 automated unit test suite (`tests/test_phase1.py`).

## [Phase 18] - 2026-09-26
### Fixed & Optimized
- **Aspect-Ratio Preserving Letterboxing**: Fixed 50% horizontal squashing in `ai/yolo_detector.py` by implementing `letterbox()` with grey (114, 114, 114) padding and exact coordinate un-padding, allowing YOLO to accurately detect mobile phones held in natural 16:9 postures.
- **Back-of-Phone Low-Light Enhancement**: Integrated dual-stage adaptive gamma (gamma=0.75) + CLAHE (clipLimit=2.2 on LAB L-channel) in `ai/postprocess.py` to lift shadow detail on dark phone chassis and reveal camera bump islands in dim cinema lighting.
- **Strict Non-Phone Class Rejection**: Fixed `ai/models/model_registry.json` COCO class mapping and implemented immediate drop filters in `YOLODetector.infer()` to strictly discard persons, chairs, bottles, cups, remotes, and any non-recording objects.
- **Physical Phone Geometry Validation**: Added `validate_phone_geometry()` verifying aspect ratio (1.10 to 3.6), minimum dimensions (>=14px), area constraints (200px <= area <= 35% frame), and anti-glare rejection for spotlights/lamps.
- **Unit Testing & Verification**: Added `tests/test_phone_filtering.py` verifying aspect-ratio preservation, geometry validation, and phone-only filtering. All 15 unit tests pass on local and remote Raspberry Pi 4.

