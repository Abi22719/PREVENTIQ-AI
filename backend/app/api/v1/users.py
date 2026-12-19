from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_roles
from app.core.database import get_db
from app.models.auth import Role, User
from app.schemas.auth import AdminUserUpdateRequest, UserOut
from app.services import auth_service


router = APIRouter(prefix="/users", tags=["Module 01 - User & Role Management"])


@router.get("", response_model=list[UserOut])
def list_users(
    role_name: Optional[str] = Query(default=None),
    account_status: Optional[str] = Query(default=None),
    _admin: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
):
    stmt = select(User).options(joinedload(User.role)).order_by(User.created_at.desc())
    if role_name:
        stmt = stmt.join(Role).where(Role.name == role_name)
    if account_status:
        stmt = stmt.where(User.account_status == account_status)
    return db.scalars(stmt).all()


@router.patch("/{user_id}", response_model=UserOut)
def update_user_role_or_status(
    user_id: int,
    payload: AdminUserUpdateRequest,
    admin: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
):
    return auth_service.admin_update_user(db, user_id, payload, admin)
