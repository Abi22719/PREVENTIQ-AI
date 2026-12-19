from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PreprocessingPipeline(Base):
    """Reusable AI preprocessing & feature engineering pipeline configuration + fitted parameters."""

    __tablename__ = "preprocessing_pipelines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    equipment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="SET NULL"), nullable=True, index=True
    )
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    config: Mapped[dict] = mapped_column(JSON, nullable=False)
    fitted_params: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    feature_names: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    runs: Mapped[list["PreprocessingRun"]] = relationship(
        "PreprocessingRun", back_populates="pipeline", cascade="all, delete-orphan"
    )


class PreprocessingRun(Base):
    """Execution record of a preprocessing pipeline (train or inference mode) with feature metadata."""

    __tablename__ = "preprocessing_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    pipeline_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("preprocessing_pipelines.id", ondelete="CASCADE"), nullable=False, index=True
    )
    upload_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sensor_uploads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quality_report_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("quality_reports.id", ondelete="SET NULL"), nullable=True
    )
    mode: Mapped[str] = mapped_column(String(20), default="train", nullable=False)  # train, inference
    status: Mapped[str] = mapped_column(String(40), default="completed", nullable=False)
    input_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    output_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    feature_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    quality_score_at_run: Mapped[float | None] = mapped_column(Float, nullable=True)
    feature_metadata: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    leakage_check_passed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    leakage_check_details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    output_filepath: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    pipeline: Mapped["PreprocessingPipeline"] = relationship("PreprocessingPipeline", back_populates="runs")


class EquipmentFeatureSummary(Base):
    """Latest engineered feature summary per equipment asset."""

    __tablename__ = "equipment_feature_summaries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    run_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("preprocessing_runs.id", ondelete="CASCADE"), nullable=False
    )
    feature_count: Mapped[int] = mapped_column(Integer, nullable=False)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    time_range_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    time_range_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    top_features: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    summary_stats: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
