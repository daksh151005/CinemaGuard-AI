"""
Camera management API (spec section 49) + a real MJPEG stream endpoint
(spec section 60 — "simple reliable streaming method" for v1).
"""
import time

import cv2
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_role
from app.core.logging_config import get_logger
from app.db.database import get_db
from app.db.models import Auditorium, Camera, User
from app.schemas.camera import CameraCreate, CameraOut, CameraTestResult, CameraUpdate
from app.services.camera_interface import CameraError
from app.services.camera_service import camera_service

router = APIRouter(prefix="/api/cameras", tags=["cameras"])
logger = get_logger(__name__)


def _get_camera_or_404(camera_id: int, db: Session) -> Camera:
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if camera is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")
    return camera


@router.get("", response_model=list[CameraOut])
def list_cameras(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.query(Camera).all()


@router.post("", response_model=CameraOut, status_code=status.HTTP_201_CREATED)
def create_camera(
    payload: CameraCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("ADMIN")),
):
    if not db.query(Auditorium).filter(Auditorium.id == payload.auditorium_id).first():
        raise HTTPException(status_code=400, detail="auditorium_id does not exist")

    if db.query(Camera).filter(Camera.camera_id == payload.camera_id).first():
        raise HTTPException(status_code=409, detail=f"Camera ID '{payload.camera_id}' already exists")

    camera = Camera(**payload.model_dump())
    db.add(camera)
    db.commit()
    db.refresh(camera)
    logger.info("Camera created: %s (%s)", camera.camera_id, camera.source_type)
    return camera


@router.put("/{camera_id}", response_model=CameraOut)
def update_camera(
    camera_id: int,
    payload: CameraUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("ADMIN")),
):
    camera = _get_camera_or_404(camera_id, db)

    was_active = camera_service.is_active(camera_id)
    if was_active:
        camera_service.stop_camera(camera_id, db)  # config changed — force a clean restart next time

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(camera, field, value)

    db.commit()
    db.refresh(camera)
    return camera


@router.delete("/{camera_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_camera(
    camera_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("ADMIN")),
):
    camera = _get_camera_or_404(camera_id, db)
    camera_service.stop_camera(camera_id, db)
    db.delete(camera)
    db.commit()


@router.post("/{camera_id}/test", response_model=CameraTestResult)
def test_camera(
    camera_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """
    Actually opens the camera, reads one real frame, then releases it.
    Never fakes success — the button in the UI drives this exact code path.
    """
    camera = _get_camera_or_404(camera_id, db)

    from app.services.camera_factory import build_camera

    instance = build_camera(camera)
    try:
        instance.start()
        frame = instance.read_frame()
        h, w = frame.shape[:2]
        return CameraTestResult(
            success=True,
            message=f"Camera '{camera.camera_id}' responded successfully.",
            actual_resolution=f"{w}x{h}",
        )
    except CameraError as exc:
        return CameraTestResult(success=False, message=str(exc), actual_resolution=None)
    finally:
        instance.stop()


@router.post("/{camera_id}/start", response_model=CameraTestResult)
def start_camera(
    camera_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    camera = _get_camera_or_404(camera_id, db)
    if not camera.enabled:
        raise HTTPException(status_code=400, detail="Camera is disabled. Enable it first.")
    try:
        instance = camera_service.start_camera(camera, db)
        w, h = instance.resolution
        return CameraTestResult(success=True, message="Camera started.", actual_resolution=f"{w}x{h}")
    except CameraError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/{camera_id}/stop", status_code=status.HTTP_204_NO_CONTENT)
def stop_camera(
    camera_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _get_camera_or_404(camera_id, db)
    camera_service.stop_camera(camera_id, db)


def _mjpeg_generator(camera_id: int, camera: Camera, db: Session):
    instance = camera_service.start_camera(camera, db)
    boundary = b"--frame"
    try:
        while camera_service.is_active(camera_id):
            try:
                frame = instance.read_frame()
            except CameraError as exc:
                logger.warning("Stream read failed for camera %s: %s", camera_id, exc)
                break
            ok, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if not ok:
                continue
            yield (
                boundary + b"\r\n"
                b"Content-Type: image/jpeg\r\n"
                b"Content-Length: " + str(len(jpeg)).encode() + b"\r\n\r\n"
                + jpeg.tobytes() + b"\r\n"
            )
            time.sleep(max(0, 1 / max(camera.fps, 1)))
    finally:
        pass  # camera stays open for other viewers / the monitoring worker; stopped via explicit /stop


@router.get("/{camera_id}/stream")
def stream_camera(
    camera_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    camera = _get_camera_or_404(camera_id, db)
    if not camera.enabled:
        raise HTTPException(status_code=400, detail="Camera is disabled.")

    return StreamingResponse(
        _mjpeg_generator(camera_id, camera, db),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )
