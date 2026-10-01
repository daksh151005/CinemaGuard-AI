"""
Runtime camera manager.

Holds at most one *active* CameraInterface instance per Camera DB row.
Single-process in-memory registry is enough for a college-project scale
deployment (one edge box per auditorium) — documented as a known
limitation if this ever needs multi-process scaling.
"""
import threading

from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.db.models import Camera, SystemLog
from app.services.camera_factory import build_camera
from app.services.camera_interface import CameraError, CameraInterface

logger = get_logger(__name__)


class CameraService:
    def __init__(self):
        self._active: dict[int, CameraInterface] = {}
        self._lock = threading.Lock()

    def start_camera(self, camera: Camera, db: Session) -> CameraInterface:
        with self._lock:
            if camera.id in self._active and self._active[camera.id].is_running():
                return self._active[camera.id]

            instance = build_camera(camera)
            try:
                instance.start()
            except CameraError as exc:
                self._log(db, "ERROR", f"Camera '{camera.camera_id}' failed to start: {exc}")
                raise

            self._active[camera.id] = instance
            self._log(db, "INFO", f"Camera '{camera.camera_id}' connected ({camera.source_type})")
            return instance

    def stop_camera(self, camera_id: int, db: Session | None = None) -> None:
        with self._lock:
            instance = self._active.pop(camera_id, None)
            if instance is not None:
                instance.stop()
                if db is not None:
                    self._log(db, "INFO", f"Camera id={camera_id} disconnected")

    def get_active(self, camera_id: int) -> CameraInterface | None:
        return self._active.get(camera_id)

    def is_active(self, camera_id: int) -> bool:
        inst = self._active.get(camera_id)
        return inst is not None and inst.is_running()

    def stop_all(self) -> None:
        with self._lock:
            for instance in self._active.values():
                instance.stop()
            self._active.clear()

    @staticmethod
    def _log(db: Session, level: str, message: str) -> None:
        db.add(SystemLog(level=level, module="camera_service", message=message))
        db.commit()
        getattr(logger, level.lower(), logger.info)(message)


# Single shared instance for the whole application (imported by routes/worker)
camera_service = CameraService()
