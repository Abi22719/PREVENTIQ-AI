from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_reset_token,
    hash_password,
    hash_reset_token,
    verify_password,
)
from app.models.auth import PasswordResetToken, RevokedToken, Role, User
from app.services import governance_service
from app.schemas.auth import (
    AdminUserUpdateRequest,
    ChangePasswordRequest,
    TokenResponse,
    UserProfileUpdateRequest,
    UserRegisterRequest,
)


DEFAULT_ROLES = [
    ("Admin", "Full system administration, user & role management, and all HVAC operations."),
    ("Facility Manager", "Manage HVAC equipment, components, sensor ingestion, quality thresholds, and AI pipelines."),
    ("Technician", "Inspect equipment, log maintenance records, upload sensor datasets, and view quality & feature outputs."),
]


def ensure_default_roles(db: Session) -> dict[str, Role]:
    """Ensure the three RBAC roles exist in the shared database."""
    existing = {r.name: r for r in db.scalars(select(Role)).all()}
    created = False
    for name, description in DEFAULT_ROLES:
        if name not in existing:
            role = Role(name=name, description=description)
            db.add(role)
            created = True
    if created:
        db.commit()
        existing = {r.name: r for r in db.scalars(select(Role)).all()}
    return existing


def seed_default_users_if_enabled(db: Session) -> None:
    """Seed development demo accounts for all three roles if DB has no users."""
    roles = ensure_default_roles(db)
    if not settings.SEED_DEFAULT_USERS:
        return
    if db.scalar(select(User.id).limit(1)) is not None:
        return

    demo_accounts = [
        ("admin@preventiq.ai", "Alex Mercer", "Admin@1234", "Admin", "Platform Operations"),
        ("manager@preventiq.ai", "Priya Nair", "Manager@1234", "Facility Manager", "Building Facilities"),
        ("tech@preventiq.ai", "Jordan Vance", "Tech@1234", "Technician", "HVAC Field Service"),
    ]
    for email, full_name, pwd, role_name, dept in demo_accounts:
        db.add(
            User(
                email=email,
                full_name=full_name,
                hashed_password=hash_password(pwd),
                role_id=roles[role_name].id,
                account_status="active",
                department=dept,
            )
        )
    db.commit()


def get_user_with_role(db: Session, user_id: int) -> Optional[User]:
    return db.scalar(
        select(User).options(joinedload(User.role)).where(User.id == user_id)
    )


def register_user(db: Session, payload: UserRegisterRequest) -> User:
    roles = ensure_default_roles(db)
    normalized_email = payload.email.strip().lower()

    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    role = roles.get(payload.role_name)
    if not role or role.name == "Admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid role selection for registration.",
        )

    user = User(
        email=normalized_email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        role_id=role.id,
        account_status="active",
        department=payload.department,
        phone=payload.phone,
    )
    db.add(user)
    db.commit()
    return get_user_with_role(db, user.id)  # type: ignore[return-value]


def authenticate_user(db: Session, email: str, password: str) -> TokenResponse:
    normalized_email = email.strip().lower()
    user = db.scalar(
        select(User).options(joinedload(User.role)).where(User.email == normalized_email)
    )
    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if user.account_status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account is currently '{user.account_status}'. Contact an administrator.",
        )

    user.last_login_at = datetime.now(timezone.utc)
    governance_service.record_audit_log(
        db,
        module="auth",
        action="user_login",
        entity_type="user",
        entity_id=user.id,
        actor=user,
    )
    db.commit()
    db.refresh(user)

    access_token, _, _ = create_access_token(user.id, user.role.name)
    refresh_token, _, _ = create_refresh_token(user.id, user.role.name)
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=user,  # type: ignore[arg-type]
    )


def refresh_access_token(db: Session, refresh_token: str) -> TokenResponse:
    payload = decode_token(refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        )

    jti = payload.get("jti")
    if jti and db.scalar(select(RevokedToken).where(RevokedToken.jti == jti)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked.",
        )

    user_id = int(payload["sub"])
    user = get_user_with_role(db, user_id)
    if not user or user.account_status != "active":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is unavailable or inactive.",
        )

    access_token, _, _ = create_access_token(user.id, user.role.name)
    new_refresh_token, _, _ = create_refresh_token(user.id, user.role.name)
    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=user,  # type: ignore[arg-type]
    )


def logout_token(db: Session, token: str, user_id: int) -> None:
    payload = decode_token(token)
    if not payload:
        return
    jti = payload.get("jti")
    exp = payload.get("exp")
    if not jti or not exp:
        return
    if db.scalar(select(RevokedToken).where(RevokedToken.jti == jti)):
        return
    expires_at = datetime.fromtimestamp(exp, tz=timezone.utc)
    db.add(RevokedToken(jti=jti, user_id=user_id, expires_at=expires_at))
    db.commit()


def create_password_reset(db: Session, email: str) -> Optional[str]:
    normalized_email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if not user:
        return None

    raw_token, token_hash = generate_reset_token()
    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES
    )
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
    )
    db.commit()
    return raw_token if settings.ENVIRONMENT == "development" else None


def confirm_password_reset(db: Session, raw_token: str, new_password: str) -> None:
    token_hash = hash_reset_token(raw_token)
    reset_entry = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    )
    now = datetime.now(timezone.utc)
    if not reset_entry or reset_entry.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or already used password reset token.",
        )

    expires_at = reset_entry.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset token has expired.",
        )

    user = db.get(User, reset_entry.user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    user.hashed_password = hash_password(new_password)
    reset_entry.used_at = now
    db.commit()


def update_user_profile(db: Session, user: User, payload: UserProfileUpdateRequest) -> User:
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.department is not None:
        user.department = payload.department.strip() or None
    if payload.phone is not None:
        user.phone = payload.phone.strip() or None
    db.commit()
    return get_user_with_role(db, user.id)  # type: ignore[return-value]


def change_user_password(db: Session, user: User, payload: ChangePasswordRequest) -> None:
    if not verify_password(payload.current_password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    user.hashed_password = hash_password(payload.new_password)
    db.commit()


def admin_update_user(db: Session, target_user_id: int, payload: AdminUserUpdateRequest, acting_admin: User) -> User:
    user = get_user_with_role(db, target_user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if payload.account_status is not None:
        if user.id == acting_admin.id and payload.account_status != "active":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Administrators cannot deactivate their own active account.",
            )
        user.account_status = payload.account_status

    if payload.role_name is not None:
        roles = ensure_default_roles(db)
        new_role = roles.get(payload.role_name)
        if not new_role:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Role not found.")
        if user.id == acting_admin.id and new_role.name != "Admin":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Administrators cannot demote their own role.",
            )
        user.role_id = new_role.id

    if payload.department is not None:
        user.department = payload.department.strip() or None

    governance_service.record_audit_log(
        db,
        module="auth",
        action="admin_update_user",
        entity_type="user",
        entity_id=user.id,
        actor=acting_admin,
        details=payload.model_dump(exclude_unset=True),
    )
    db.commit()
    return get_user_with_role(db, user.id)  # type: ignore[return-value]
