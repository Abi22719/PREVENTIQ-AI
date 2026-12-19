from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class QualityThreshold(Base):
    """Configurable data quality thresholds per HVAC sensor type (global or per equipment)."""

    __tablename__ = "quality_thresholds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=True, index=True
    )
    sensor_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    expected_unit: Mapped[str] = mapped_column(String(40), nullable=False)
    min_valid: Mapped[float] = mapped_column(Float, nullable=False)
    max_valid: Mapped[float] = mapped_column(Float, nullable=False)
    zscore_threshold: Mapped[float] = mapped_column(Float, default=3.5, nullable=False)
    iqr_multiplier: Mapped[float] = mapped_column(Float, default=1.5, nullable=False)
    stuck_window_min_points: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    stuck_tolerance: Mapped[float] = mapped_column(Float, default=0.0001, nullable=False)
    sudden_shift_sigma: Mapped[float] = mapped_column(Float, default=4.0, nullable=False)
    drift_slope_threshold: Mapped[float] = mapped_column(Float, default=0.05, nullable=False)
    max_gap_seconds: Mapped[int] = mapped_column(Integer, default=900, nullable=False)
    updated_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class QualityReport(Base):
    """Dataset-level Sensor Trust & Data Quality Engine assessment."""

    __tablename__ = "quality_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    upload_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sensor_uploads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)
    trust_grade: Mapped[str] = mapped_column(String(4), nullable=False)  # A, B, C, D, F
    completeness_score: Mapped[float] = mapped_column(Float, nullable=False)
    consistency_score: Mapped[float] = mapped_column(Float, nullable=False)
    validity_score: Mapped[float] = mapped_column(Float, nullable=False)
    timeliness_score: Mapped[float] = mapped_column(Float, nullable=False)
    stability_score: Mapped[float] = mapped_column(Float, nullable=False)
    total_warnings: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    score_breakdown: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    analyzed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    analyzed_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)

    upload: Mapped["SensorUpload"] = relationship("SensorUpload", back_populates="quality_reports")
    sensor_scores: Mapped[list["SensorQualityScore"]] = relationship(
        "SensorQualityScore", back_populates="report", cascade="all, delete-orphan"
    )
    warnings: Mapped[list["QualityWarning"]] = relationship(
        "QualityWarning", back_populates="report", cascade="all, delete-orphan"
    )
    cleaned_readings: Mapped[list["CleanedSensorReading"]] = relationship(
        "CleanedSensorReading", back_populates="report", cascade="all, delete-orphan"
    )


class SensorQualityScore(Base):
    """Per-sensor quality metrics inside a dataset quality report."""

    __tablename__ = "sensor_quality_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    report_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("quality_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sensor_name: Mapped[str] = mapped_column(String(120), nullable=False)
    sensor_type: Mapped[str] = mapped_column(String(60), nullable=False)
    unit: Mapped[str] = mapped_column(String(40), nullable=False)
    quality_score: Mapped[float] = mapped_column(Float, nullable=False)
    missing_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    outlier_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    stuck_segments: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    shift_events: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    drift_detected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    unit_consistent: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    range_violations: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    stats: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    report: Mapped["QualityReport"] = relationship("QualityReport", back_populates="sensor_scores")


class QualityWarning(Base):
    """Actionable quality warning with affected sensor, time range, reason, and diagnostic nuance."""

    __tablename__ = "quality_warnings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    report_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("quality_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sensor_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    warning_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)  # info, warning, critical
    start_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    affected_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    is_potential_fault: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    diagnostic_note: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    report: Mapped["QualityReport"] = relationship("QualityReport", back_populates="warnings")


class CleanedSensorReading(Base):
    """Cleaned time-series stored separately from original SensorReading records."""

    __tablename__ = "cleaned_sensor_readings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    report_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("quality_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_reading_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("sensor_readings.id", ondelete="SET NULL"), nullable=True
    )
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    sensor_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    sensor_type: Mapped[str] = mapped_column(String(60), nullable=False)
    unit: Mapped[str] = mapped_column(String(40), nullable=False)
    original_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    cleaned_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    cleaning_action: Mapped[str] = mapped_column(String(40), default="kept", nullable=False)
    quality_flag: Mapped[str] = mapped_column(String(40), default="ok", nullable=False)

    report: Mapped["QualityReport"] = relationship("QualityReport", back_populates="cleaned_readings")
