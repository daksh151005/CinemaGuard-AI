from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

SourceType = Literal["USB", "RTSP", "RASPBERRY_PI", "VIDEO_FILE", "MOCK"]


class CameraCreate(BaseModel):
    camera_id: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=120)
    source: str
    source_type: SourceType
    auditorium_id: int
    location: str | None = None
    resolution: str = "1280x720"
    fps: int = Field(default=15, ge=1, le=60)
    night_vision: bool = False
    enabled: bool = True


class CameraUpdate(BaseModel):
    name: str | None = None
    source: str | None = None
    source_type: SourceType | None = None
    location: str | None = None
    resolution: str | None = None
    fps: int | None = Field(default=None, ge=1, le=60)
    night_vision: bool | None = None
    enabled: bool | None = None


class CameraOut(BaseModel):
    id: int
    camera_id: str
    name: str
    source: str
    source_type: str
    auditorium_id: int
    location: str | None
    resolution: str
    fps: int
    night_vision: bool
    enabled: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CameraTestResult(BaseModel):
    success: bool
    message: str
    actual_resolution: str | None = None
