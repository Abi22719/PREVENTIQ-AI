from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TechnicalDocument(Base):
    """Approved HVAC maintenance & troubleshooting SOP documents used to ground Technician AI Copilot."""

    __tablename__ = "technical_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    doc_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    equipment_category: Mapped[str] = mapped_column(String(50), default="AHU", nullable=False)
    fault_topic: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    section_title: Mapped[str] = mapped_column(String(160), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    inspection_steps: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class CopilotConversation(Base):
    """Equipment-scoped Technician AI Copilot conversation thread."""

    __tablename__ = "copilot_conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="SET NULL"), nullable=True, index=True
    )
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    messages: Mapped[list["CopilotMessage"]] = relationship(
        "CopilotMessage", back_populates="conversation", cascade="all, delete-orphan"
    )


class CopilotMessage(Base):
    """Individual question or structured, evidence-grounded Copilot answer with technician feedback."""

    __tablename__ = "copilot_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    conversation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("copilot_conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user, assistant
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    structured_response: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    technician_feedback: Mapped[str | None] = mapped_column(String(30), nullable=True)  # helpful, incomplete, inaccurate
    technician_observation: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    conversation: Mapped["CopilotConversation"] = relationship("CopilotConversation", back_populates="messages")
