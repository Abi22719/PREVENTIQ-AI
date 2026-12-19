from typing import Any, Optional
from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.auth import User
from app.models.governance import Notification, SystemAuditLog


def create_notification(
    db: Session,
    category: str,
    severity: str,
    title: str,
    message: str,
    equipment_id: Optional[int] = None,
    user_id: Optional[int] = None,
    target_role: Optional[str] = None,
    link_path: Optional[str] = None,
    commit: bool = False,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        target_role=target_role,
        equipment_id=equipment_id,
        category=category,
        severity=severity,
        title=title[:200],
        message=message,
        link_path=link_path,
    )
    db.add(notif)
    if commit:
        db.commit()
        db.refresh(notif)
    return notif


def list_notifications_for_user(db: Session, user: User, unread_only: bool = False) -> list[Notification]:
    stmt = (
        select(Notification)
        .where(
            or_(
                Notification.user_id == user.id,
                Notification.target_role == user.role.name,
                (Notification.user_id.is_(None) & Notification.target_role.is_(None)),
            )
        )
        .order_by(Notification.created_at.desc())
        .limit(50)
    )
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    return list(db.scalars(stmt).all())


def mark_notification_read(db: Session, notification_id: int) -> Notification:
    notif = db.get(Notification, notification_id)
    if not notif:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    notif.is_read = True
    db.commit()
    db.refresh(notif)
    return notif


def mark_all_notifications_read(db: Session, user: User) -> int:
    items = list_notifications_for_user(db, user, unread_only=True)
    for item in items:
        item.is_read = True
    db.commit()
    return len(items)


def record_audit_log(
    db: Session,
    module: str,
    action: str,
    entity_type: str,
    entity_id: Optional[Any] = None,
    actor: Optional[User] = None,
    actor_user_id: Optional[int] = None,
    details: Optional[dict[str, Any]] = None,
    commit: bool = False,
) -> SystemAuditLog:
    if actor is None and actor_user_id is not None:
        actor = db.get(User, actor_user_id)
    entry = SystemAuditLog(
        actor_user_id=actor.id if actor else actor_user_id,
        actor_email=actor.email if actor else None,
        actor_role=actor.role.name if (actor and actor.role) else None,
        module=module,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        details=details or {},
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    return entry


def list_audit_logs(
    db: Session,
    module: Optional[str] = None,
    limit: int = 100,
) -> list[SystemAuditLog]:
    stmt = select(SystemAuditLog).order_by(SystemAuditLog.created_at.desc()).limit(limit)
    if module:
        stmt = stmt.where(SystemAuditLog.module == module)
    return list(db.scalars(stmt).all())
