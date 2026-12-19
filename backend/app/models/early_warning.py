from datetime import datetime, timezone
from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class EarlyWarningConfig(Base):
    """Configurable per-equipment or default early warning thresholds and criticality."""

    __tablename__ = "early_warning_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), unique=True, nullable=True, index=True
    )
    criticality: Mapped[str] = mapped_column(String(30), default="medium", nullable=False)
    attention_anomaly_rate: Mapped[float] = mapped_column(Float, default=0.05, nullable=False)
    warning_anomaly_rate: Mapped[float] = mapped_column(Float, default=0.15, nullable=False)
    critical_anomaly_rate: Mapped[float] = mapped_column(Float, default=0.30, nullable=False)
    trend_slope_threshold: Mapped[float] = mapped_column(Float, default=0.15, nullable=False)
    repeated_anomaly_window_count: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    updated_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class EarlyWarningAlert(Base):
    """Evidence-based early warning alert (NORMAL, ATTENTION, WARNING, CRITICAL) with escalation."""

    __tablename__ = "early_warning_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    warning_level: Mapped[str] = mapped_column(
        String(20), nullable=False, index=True
    )  # NORMAL, ATTENTION, WARNING, CRITICAL
    detected_abnormality: Mapped[str] = mapped_column(String(250), nullable=False)
    supporting_evidence: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    alert_status: Mapped[str] = mapped_column(
        String(30), default="active", nullable=False, index=True
    )  # active, acknowledged, escalated, resolved
    escalation_level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    acknowledged_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
