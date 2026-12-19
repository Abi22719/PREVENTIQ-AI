from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MLModelRegistry(Base):
    """Versioned ML model registry storing artifacts, training metadata, and measured evaluation metrics."""

    __tablename__ = "ml_model_registry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    model_type: Mapped[str] = mapped_column(
        String(60), nullable=False, index=True
    )  # isolation_forest, xgboost_classifier, random_forest_classifier
    equipment_category: Mapped[str] = mapped_column(String(50), default="all", nullable=False, index=True)
    task_type: Mapped[str] = mapped_column(
        String(50), nullable=False
    )  # anomaly_detection, fault_classification
    artifact_path: Mapped[str] = mapped_column(String(500), nullable=False)
    feature_names: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    class_labels: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    training_metadata: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    evaluation_metrics: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    is_baseline: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)


class FaultDetectionRun(Base):
    """Execution summary of Multi-Model HVAC Fault Detection on an equipment dataset."""

    __tablename__ = "fault_detection_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    upload_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sensor_uploads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    preprocessing_run_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("preprocessing_runs.id", ondelete="SET NULL"), nullable=True
    )
    quality_report_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("quality_reports.id", ondelete="SET NULL"), nullable=True
    )
    anomaly_model_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("ml_model_registry.id"), nullable=False
    )
    classifier_model_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("ml_model_registry.id"), nullable=True
    )
    overall_condition: Mapped[str] = mapped_column(
        String(50), default="normal", nullable=False
    )  # normal, abnormal_anomaly_detected, fault_predicted
    total_samples: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    anomaly_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fault_prediction_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    quality_score_at_run: Mapped[float | None] = mapped_column(Float, nullable=True)
    summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    anomalies: Mapped[list["AnomalyDetectionRecord"]] = relationship(
        "AnomalyDetectionRecord", back_populates="detection_run", cascade="all, delete-orphan"
    )


class AnomalyDetectionRecord(Base):
    """Per-timestamp anomaly & operating-condition record with supporting sensor readings."""

    __tablename__ = "anomaly_detection_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    detection_run_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("fault_detection_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    anomaly_score: Mapped[float] = mapped_column(Float, nullable=False)
    raw_decision_score: Mapped[float] = mapped_column(Float, nullable=False)
    is_anomaly: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    operating_condition: Mapped[str] = mapped_column(String(30), default="normal", nullable=False)
    classifier_prediction: Mapped[str | None] = mapped_column(String(80), nullable=True)
    classifier_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    distinction_note: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_readings: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    missing_features_imputed: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    detection_run: Mapped["FaultDetectionRun"] = relationship("FaultDetectionRun", back_populates="anomalies")
