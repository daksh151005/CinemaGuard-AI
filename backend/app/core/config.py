"""
Central application configuration.

Everything that can change between a laptop dev machine and a Raspberry Pi
deployment lives here, sourced from environment variables / .env — never
hard-coded in application code (see spec section 64/91).
"""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # App
    app_env: str = "development"
    secret_key: str = "insecure-dev-key-override-in-env"
    access_token_expire_minutes: int = 480
    demo_mode: bool = True

    # Database
    database_url: str = "sqlite:///./cinemaguard.db"

    # AI
    model_path: str = "models/yolov8n.pt"
    confidence_threshold: float = 0.60
    nms_threshold: float = 0.45
    target_classes: str = "cell phone"  # comma-separated COCO class names to treat as "phone"

    # Camera
    camera_source: str = "0"
    camera_source_type: str = "USB"

    # Evidence
    evidence_dir: str = "./evidence"
    evidence_retention_days: int = 30

    # Alerts
    whatsapp_enabled: bool = False
    whatsapp_api_url: str = ""
    whatsapp_api_key: str = ""
    whatsapp_recipient: str = ""

    gsm_enabled: bool = False
    gsm_port: str = ""

    # Hardware
    esp32_enabled: bool = False
    esp32_port: str = ""

    ir_enabled: bool = False
    ir_gpio: str = ""

    # CORS
    frontend_origin: str = "http://localhost:5173"

    @property
    def target_class_list(self) -> list[str]:
        return [c.strip() for c in self.target_classes.split(",") if c.strip()]


@lru_cache
def get_settings() -> Settings:
    """Settings are cached — construct once, reuse everywhere via DI."""
    return Settings()
