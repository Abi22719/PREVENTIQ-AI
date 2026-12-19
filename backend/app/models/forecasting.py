from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SensorForecastRun(Base):
    """
    Versioned sensor trend forecast with prediction intervals, baseline comparisons,
    conditional RUL estimation, data-quality adjustment, and explicit limitations.
    """

    __tablename__ = "sensor_forecast_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    upload_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("sensor_uploads.id", ondelete="SET NULL"), nullable=True
    )
    quality_report_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("quality_reports.id", ondelete="SET NULL"), nullable=True
    )
    forecast_version: Mapped[str] = mapped_column(String(40), nullable=False)
    target_sensor: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    horizon_steps: Mapped[int] = mapped_column(Integer, nullable=False)
    step_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    baseline_mean: Mapped[float] = mapped_column(Float, nullable=False)
    baseline_std: Mapped[float] = mapped_column(Float, nullable=False)
    current_value: Mapped[float] = mapped_column(Float, nullable=False)
    degradation_slope_per_hour: Mapped[float] = mapped_column(Float, nullable=False)
    risk_trend: Mapped[str] = mapped_column(
        String(30), default="stable", nullable=False
    )  # stable, watch, increasing_risk
    rul_supported: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rul_estimate_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    rul_confidence_interval: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    rul_limitation_note: Mapped[str] = mapped_column(Text, nullable=False)
    data_quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    insufficient_history: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    limitations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    forecast_points: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    evaluation_metrics: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
