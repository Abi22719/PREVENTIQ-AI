from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CalibrationParameterVersion(Base):
    """Versioned calibration parameters fitted strictly on a historical calibration dataset."""

    __tablename__ = "calibration_parameter_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_tag: Mapped[str] = mapped_column(String(40), nullable=False)
    target_sensor: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    calibration_upload_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("sensor_uploads.id", ondelete="SET NULL"), nullable=True
    )
    calibration_time_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    calibration_time_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    parameters: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    calibration_error_metrics: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SimulationValidationReport(Base):
    """Independent validation comparing simulated outputs against measured data (separate from calibration data)."""

    __tablename__ = "simulation_validation_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    calibration_version_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("calibration_parameter_versions.id", ondelete="SET NULL"), nullable=True
    )
    validation_upload_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sensor_uploads.id", ondelete="CASCADE"), nullable=False
    )
    validation_time_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    validation_time_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    target_sensor: Mapped[str] = mapped_column(String(120), nullable=False)
    mae: Mapped[float] = mapped_column(Float, nullable=False)
    rmse: Mapped[float] = mapped_column(Float, nullable=False)
    mape_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    validation_status: Mapped[str] = mapped_column(
        String(40), nullable=False
    )  # acceptable, poor_performance, uncalibrated_baseline
    independent_split_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    comparison_series: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    uncertainty_and_limitations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    validation_disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
