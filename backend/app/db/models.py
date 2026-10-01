"""
ORM models.

9 tables (trimmed from the original 11 — AIModel and DeviceStatus folded
into SystemSetting + a computed /system/health endpoint, see architecture
notes). Enums are stored as plain strings for SQLite simplicity but
validated at the Pydantic schema layer.
"""
import enum
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UserRole(str, enum.Enum):
    ADMIN = "ADMIN"
    STAFF = "STAFF"
    VIEWER = "VIEWER"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default=UserRole.VIEWER.value)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Auditorium(Base):
    __tablename__ = "auditoriums"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    code: Mapped[str] = mapped_column(String(20), unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    total_seats: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    cameras: Mapped[list["Camera"]] = relationship(back_populates="auditorium")
    seats: Mapped[list["Seat"]] = relationship(back_populates="auditorium")


class Camera(Base):
    __tablename__ = "cameras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    camera_id: Mapped[str] = mapped_column(String(50), unique=True)  # e.g. "CAM-01"
    name: Mapped[str] = mapped_column(String(120))
    source: Mapped[str] = mapped_column(String(255))  # "0", file path, or RTSP url
    source_type: Mapped[str] = mapped_column(String(20))  # USB / RTSP / RASPBERRY_PI / VIDEO_FILE / MOCK
    auditorium_id: Mapped[int] = mapped_column(ForeignKey("auditoriums.id"))
    location: Mapped[str | None] = mapped_column(String(120), nullable=True)
    resolution: Mapped[str] = mapped_column(String(20), default="1280x720")
    fps: Mapped[int] = mapped_column(Integer, default=15)
    night_vision: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    auditorium: Mapped["Auditorium"] = relationship(back_populates="cameras")
    seats: Mapped[list["Seat"]] = relationship(back_populates="camera")


class Seat(Base):
    __tablename__ = "seats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    auditorium_id: Mapped[int] = mapped_column(ForeignKey("auditoriums.id"))
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id"))
    row_label: Mapped[str] = mapped_column(String(5))  # "B"
    seat_number: Mapped[int] = mapped_column(Integer)  # 12
    seat_label: Mapped[str] = mapped_column(String(10), index=True)  # "B12"
    polygon_coordinates: Mapped[list] = mapped_column(JSON)  # [[x,y], [x,y], ...]
    center_x: Mapped[float] = mapped_column(Float, default=0.0)
    center_y: Mapped[float] = mapped_column(Float, default=0.0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    auditorium: Mapped["Auditorium"] = relationship(back_populates="seats")
    camera: Mapped["Camera"] = relationship(back_populates="seats")


class Detection(Base):
    __tablename__ = "detections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id"))
    auditorium_id: Mapped[int] = mapped_column(ForeignKey("auditoriums.id"))
    seat_id: Mapped[int | None] = mapped_column(ForeignKey("seats.id"), nullable=True)
    seat_label: Mapped[str] = mapped_column(String(10), default="UNKNOWN")
    object_type: Mapped[str] = mapped_column(String(30))  # "phone" (v1 scope — see AI notes)
    confidence: Mapped[float] = mapped_column(Float)
    seat_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    bounding_box: Mapped[dict] = mapped_column(JSON)  # {x1,y1,x2,y2}
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    frame_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evidence_id: Mapped[int | None] = mapped_column(ForeignKey("evidence.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="VALID")

    evidence: Mapped["Evidence"] = relationship(foreign_keys=[evidence_id])
    alerts: Mapped[list["Alert"]] = relationship(back_populates="detection")


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    detection_id: Mapped[int] = mapped_column(ForeignKey("detections.id"))
    alert_type: Mapped[str] = mapped_column(String(20))  # MOCK / WHATSAPP / SMS / BUZZER
    recipient: Mapped[str | None] = mapped_column(String(120), nullable=True)
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="PENDING")  # PENDING/SENT/FAILED
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    detection: Mapped["Detection"] = relationship(back_populates="alerts")


class Evidence(Base):
    __tablename__ = "evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    detection_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id"))
    auditorium_id: Mapped[int] = mapped_column(ForeignKey("auditoriums.id"))
    seat_id: Mapped[int | None] = mapped_column(ForeignKey("seats.id"), nullable=True)
    file_path: Mapped[str] = mapped_column(String(500))
    file_type: Mapped[str] = mapped_column(String(10), default="image")  # image / video
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    evidence_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SystemLog(Base):
    __tablename__ = "system_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    level: Mapped[str] = mapped_column(String(10))  # INFO/WARNING/ERROR/CRITICAL
    module: Mapped[str] = mapped_column(String(50))
    message: Mapped[str] = mapped_column(Text)
    log_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    value: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(50), default="general")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
