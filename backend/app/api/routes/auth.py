from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.core.security import create_access_token, verify_password
from app.db.database import get_db
from app.db.models import SystemLog, User
from app.schemas.auth import LoginRequest, TokenResponse, UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = get_logger(__name__)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()

    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")

    token = create_access_token(subject=user.email, role=user.role)

    db.add(SystemLog(level="INFO", module="auth", message=f"User login: {user.email}", log_metadata={"role": user.role}))
    db.commit()
    logger.info("User logged in: %s (%s)", user.email, user.role)

    return TokenResponse(access_token=token, user=UserOut.model_validate(user))
