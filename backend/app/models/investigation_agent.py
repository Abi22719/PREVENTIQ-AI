from datetime import datetime, timezone
from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class FailureInvestigationReport(Base):
    """
    AI Failure Investigation Agent report synthesizing abnormal readings, specs,
    historical trends, failure memory, competing hypotheses, and missing evidence.
    """

    __tablename__ = "failure_investigation_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    detection_run_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("fault_detection_runs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(
        String(40), default="completed", nullable=False
    )  # completed, insufficient_evidence
    detected_abnormality: Mapped[str] = mapped_column(String(250), nullable=False)
    abnormal_readings: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    historical_operating_conditions: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    possible_causes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    missing_evidence: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    historical_incidents_used: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    investigation_confidence_label: Mapped[str] = mapped_column(String(30), nullable=False)  # high, medium, low, insufficient
    investigation_confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    recommended_inspections: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    suggested_next_actions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    hypothesis_disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
