"""
Maps a Camera DB row's source_type to a concrete CameraInterface
implementation. This is the ONLY place in the app that should know these
class names — everything else just calls CameraInterface methods.
"""
from app.db.models import Camera
from app.services.camera_interface import CameraError, CameraInterface
from app.services.camera_mock import MockCamera, RaspberryPiCamera
from app.services.camera_real import USBWebcamCamera, VideoFileCamera


def build_camera(camera: Camera) -> CameraInterface:
    source_type = camera.source_type.upper()

    if source_type == "USB":
        return USBWebcamCamera(source=camera.source, target_fps=camera.fps)
    if source_type == "VIDEO_FILE":
        return VideoFileCamera(source=camera.source, target_fps=camera.fps)
    if source_type == "MOCK":
        return MockCamera()
    if source_type == "RASPBERRY_PI":
        return RaspberryPiCamera()
    if source_type == "RTSP":
        # RTSP shares OpenCV's VideoCapture path with a URL string as source —
        # reuses VideoFileCamera's streaming semantics (no looping needed for a live stream).
        cam = VideoFileCamera(source=camera.source, loop=False, target_fps=camera.fps)
        return cam

    raise CameraError(f"Unknown camera source_type: '{camera.source_type}'")
