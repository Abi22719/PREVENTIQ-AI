from datetime import datetime
from typing import Any, Optional
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.services import governance_service


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: Optional[int] = None
    target_role: Optional[str] = None
    equipment_id: Optional[int] = None
    category: str
    severity: str
    title: str
    message: str
    link_path: Optional[str] = None
    is_read: bool
    created_at: datetime


class SystemAuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_user_id: Optional[int] = None
    actor_email: Optional[str] = None
    actor_role: Optional[str] = None
    module: str
    action: str
    entity_type: str
    entity_id: Optional[str] = None
    details: dict[str, Any]
    created_at: datetime


router = APIRouter(tags=["Platform Notifications & Audit Trail"])


@router.get("/notifications", response_model=list[NotificationOut])
def get_my_notifications(
    unread_only: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return governance_service.list_notifications_for_user(db, current_user, unread_only=unread_only)


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_read(
    notification_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return governance_service.mark_notification_read(db, notification_id)


@router.post("/notifications/read-all")
def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    count = governance_service.mark_all_notifications_read(db, current_user)
    return {"marked_read": count}


@router.get("/audit-logs", response_model=list[SystemAuditLogOut])
def get_system_audit_logs(
    module: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return governance_service.list_audit_logs(db, module=module, limit=limit)
