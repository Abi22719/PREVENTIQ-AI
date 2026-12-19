from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ExplainabilityReport(Base):
    """
    SHAP explainability, model disagreement, evaluation metrics, and reliability
    assessment separating model confidence, data quality, and measured performance.
    """

    __tablename__ = "explainability_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    detection_run_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("fault_detection_runs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    investigation_case_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("fault_investigation_cases.id", ondelete="SET NULL"), nullable=True, index=True
    )
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("ml_model_registry.id"), nullable=False
    )
    model_version: Mapped[str] = mapped_column(String(40), nullable=False)
    dataset_description: Mapped[str] = mapped_column(String(300), nullable=False)
    training_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    global_feature_importance: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    local_explanations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    evaluation_metrics: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    feedback_tracking: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    model_disagreement_detected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    disagreement_details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    reliability_panel: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    non_causal_disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
