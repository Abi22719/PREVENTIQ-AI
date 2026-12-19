from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.copilot import CopilotConversation, TechnicalDocument
from app.schemas.copilot import (
    CopilotAskRequest,
    CopilotConversationOut,
    CopilotFeedbackRequest,
    CopilotMessageOut,
    TechnicalDocumentOut,
)
from app.services import copilot_service


router = APIRouter(prefix="/copilot", tags=["Technician AI Copilot"])


@router.get("/docs", response_model=list[TechnicalDocumentOut])
def list_approved_docs(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    copilot_service.ensure_approved_technical_docs(db)
    return list(
        db.scalars(
            select(TechnicalDocument)
            .where(TechnicalDocument.is_approved.is_(True))
            .order_by(TechnicalDocument.doc_code)
        ).all()
    )


@router.get("/conversations", response_model=list[CopilotConversationOut])
def list_conversations(
    equipment_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(CopilotConversation)
        .options(selectinload(CopilotConversation.messages))
        .order_by(desc(CopilotConversation.created_at))
    )
    if equipment_id is not None:
        stmt = stmt.where(CopilotConversation.equipment_id == equipment_id)
    return list(db.scalars(stmt).all())


@router.post("/ask", response_model=CopilotConversationOut, status_code=status.HTTP_201_CREATED)
def ask_copilot(
    payload: CopilotAskRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return copilot_service.ask_copilot(db, payload, current_user.id)


@router.post("/messages/{message_id}/feedback", response_model=CopilotMessageOut)
def submit_feedback(
    message_id: int,
    payload: CopilotFeedbackRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return copilot_service.submit_copilot_feedback(db, message_id, payload, current_user.id)
