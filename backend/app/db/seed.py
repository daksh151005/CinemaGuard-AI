"""
One-time seed script.

Run with:  python -m app.db.seed

Creates:
- One ADMIN user (credentials printed once, change immediately)
- One demo auditorium (AUD-01) + one demo camera (CAM-01)
  so later phases (seat mapping, monitoring) have something to attach to.

Safe to re-run — skips anything that already exists.
"""
from app.core.logging_config import get_logger, setup_logging
from app.core.security import hash_password
from app.db.database import SessionLocal, init_db
from app.db.models import Auditorium, Camera, SystemLog, User, UserRole

setup_logging()
logger = get_logger(__name__)

DEFAULT_ADMIN_EMAIL = "admin@cinemaguard.ai"
DEFAULT_ADMIN_PASSWORD = "ChangeMe123!"  # noqa: S105 — dev-only seed default, printed with a warning


def seed():
    init_db()
    db = SessionLocal()
    try:
        if not db.query(User).filter(User.email == DEFAULT_ADMIN_EMAIL).first():
            admin = User(
                name="System Administrator",
                email=DEFAULT_ADMIN_EMAIL,
                password_hash=hash_password(DEFAULT_ADMIN_PASSWORD),
                role=UserRole.ADMIN.value,
                is_active=True,
            )
            db.add(admin)
            db.add(SystemLog(level="INFO", module="seed", message="Default admin user created"))
            print("=" * 60)
            print("CREATED DEFAULT ADMIN USER")
            print(f"  email:    {DEFAULT_ADMIN_EMAIL}")
            print(f"  password: {DEFAULT_ADMIN_PASSWORD}")
            print("  >>> CHANGE THIS PASSWORD BEFORE ANY REAL DEPLOYMENT <<<")
            print("=" * 60)
        else:
            print(f"Admin user already exists ({DEFAULT_ADMIN_EMAIL}) — skipping.")

        if not db.query(Auditorium).filter(Auditorium.code == "AUD-01").first():
            aud = Auditorium(
                name="Auditorium 1",
                code="AUD-01",
                description="Demo auditorium seeded for development",
                total_rows=6,
                total_seats=90,
                enabled=True,
            )
            db.add(aud)
            db.flush()  # get aud.id before creating the camera

            cam = Camera(
                camera_id="CAM-01",
                name="Main Hall Camera",
                source="0",  # default webcam index
                source_type="USB",
                auditorium_id=aud.id,
                location="Front center, ceiling mount",
                resolution="1280x720",
                fps=15,
                night_vision=False,
                enabled=True,
            )
            db.add(cam)
            db.add(SystemLog(level="INFO", module="seed", message="Demo auditorium + camera created"))
            print("Created demo auditorium AUD-01 with camera CAM-01 (source=0, your default webcam).")
        else:
            print("Demo auditorium AUD-01 already exists — skipping.")

        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    seed()
