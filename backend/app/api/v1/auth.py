from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_token_and_user, get_current_user
from app.core.database import get_db
from app.models.auth import Role, User
from app.schemas.auth import (
    ChangePasswordRequest,
    MessageResponse,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RefreshTokenRequest,
    RoleOut,
    TokenResponse,
    UserLoginRequest,
    UserOut,
    UserProfileUpdateRequest,
    UserRegisterRequest,
)
from app.services import auth_service


router = APIRouter(prefix="/auth", tags=["Module 01 - Authentication"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterRequest, db: Session = Depends(get_db)):
    return auth_service.register_user(db, payload)


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLoginRequest, db: Session = Depends(get_db)):
    return auth_service.authenticate_user(db, payload.email, payload.password)


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(payload: RefreshTokenRequest, db: Session = Depends(get_db)):
    return auth_service.refresh_access_token(db, payload.refresh_token)


@router.post("/logout", response_model=MessageResponse)
def logout(
    token_and_user: tuple[str, User] = Depends(get_current_token_and_user),
    db: Session = Depends(get_db),
):
    token, user = token_and_user
    auth_service.logout_token(db, token, user.id)
    return MessageResponse(message="Successfully logged out and revoked access token.")


@router.post("/password-reset/request", response_model=MessageResponse)
def request_password_reset(payload: PasswordResetRequest, db: Session = Depends(get_db)):
    preview_token = auth_service.create_password_reset(db, payload.email)
    return MessageResponse(
        message="If an account matches this email, password reset instructions have been issued.",
        reset_token_preview=preview_token,
    )


@router.post("/password-reset/confirm", response_model=MessageResponse)
def confirm_password_reset(payload: PasswordResetConfirmRequest, db: Session = Depends(get_db)):
    auth_service.confirm_password_reset(db, payload.token, payload.new_password)
    return MessageResponse(message="Password has been reset successfully.")


@router.get("/me", response_model=UserOut)
def get_my_profile(current_user: User = Depends(get_current_user)):
    return current_user


@router.put("/me", response_model=UserOut)
def update_my_profile(
    payload: UserProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return auth_service.update_user_profile(db, current_user, payload)


@router.post("/me/change-password", response_model=MessageResponse)
def change_my_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    auth_service.change_user_password(db, current_user, payload)
    return MessageResponse(message="Password updated successfully.")


@router.get("/roles", response_model=list[RoleOut])
def list_roles(db: Session = Depends(get_db)):
    auth_service.ensure_default_roles(db)
    return db.scalars(select(Role).order_by(Role.id)).all()
