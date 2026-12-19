from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class FaultInvestigationCase(Base):
    """
    Open-set fault classification & technician confirmation record.
    Separates model predictions (including 'unknown_requires_investigation') from
    technician-confirmed ground-truth faults.
    """

    __tablename__ = "fault_investigation_cases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    detection_run_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("fault_detection_runs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    anomaly_record_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("anomaly_detection_records.id", ondelete="SET NULL"), nullable=True
    )
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("ml_model_registry.id"), nullable=True
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    predicted_fault_category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    is_open_set_unknown: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    open_set_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    distance_to_known_centroid: Mapped[float | None] = mapped_column(Float, nullable=True)
    class_probabilities: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    supporting_evidence: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    model_limitations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    sensor_snapshot: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    investigation_status: Mapped[str] = mapped_column(
        String(40), default="pending_review", nullable=False, index=True
    )  # pending_review, confirmed, unknown_archived, dismissed
    technician_confirmed_fault: Mapped[str | None] = mapped_column(String(80), nullable=True)
    technician_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmed_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
