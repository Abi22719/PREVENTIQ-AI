from datetime import datetime, timezone
from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SensorDiagnosticAssessment(Base):
    """
    Distinguishes genuine equipment malfunction from faulty sensors, communication loss,
    missing data, temporary operating-condition shifts, or insufficient evidence.
    """

    __tablename__ = "sensor_diagnostic_assessments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    upload_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("sensor_uploads.id", ondelete="SET NULL"), nullable=True
    )
    sensor_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    sensor_type: Mapped[str] = mapped_column(String(60), nullable=False)
    sensor_status: Mapped[str] = mapped_column(
        String(40), nullable=False
    )  # healthy, faulty, communication_loss, frozen, missing_data, unverified
    equipment_status: Mapped[str] = mapped_column(
        String(40), nullable=False
    )  # normal, suspected_malfunction, transient_operating_change, unknown
    failure_classification: Mapped[str] = mapped_column(
        String(60), nullable=False, index=True
    )  # genuine_equipment_malfunction, faulty_sensor, sensor_communication_failure, missing_sensor_data, temporary_operating_condition_change, unknown_or_insufficient_evidence
    detected_issue: Mapped[str] = mapped_column(String(250), nullable=False)
    supporting_evidence: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    diagnostic_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    recommended_verification_steps: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    sensor_fault_disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
