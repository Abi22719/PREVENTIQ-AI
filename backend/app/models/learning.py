from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MaintenanceOutcomeFeedback(Base):
    """
    Outcome verification record capturing recommendation acceptance, technician findings,
    before/after sensor readings, and verified ground-truth separation.
    """

    __tablename__ = "maintenance_outcome_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    work_order_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("work_orders.id", ondelete="SET NULL"), nullable=True
    )
    optimization_run_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("maintenance_optimization_runs.id", ondelete="SET NULL"), nullable=True
    )
    investigation_case_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("fault_investigation_cases.id", ondelete="SET NULL"), nullable=True
    )
    recommendation_decision: Mapped[str] = mapped_column(
        String(30), default="accepted", nullable=False
    )  # accepted, rejected, postponed
    original_predicted_fault: Mapped[str | None] = mapped_column(String(80), nullable=True)
    technician_confirmed_fault: Mapped[str | None] = mapped_column(String(80), nullable=True)
    is_ground_truth_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    verified_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    maintenance_action_taken: Mapped[str] = mapped_column(Text, default="", nullable=False)
    replaced_components: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    before_readings: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    after_readings: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    outcome_status: Mapped[str] = mapped_column(
        String(30), default="inconclusive", nullable=False
    )  # improved, persisted, returned, inconclusive
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ModelRetrainingRun(Base):
    """
    Controlled model retraining & deployment lifecycle requiring evaluation and Admin approval
    with full version history & rollback support.
    """

    __tablename__ = "model_retraining_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    base_model_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("ml_model_registry.id", ondelete="SET NULL"), nullable=True
    )
    candidate_model_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("ml_model_registry.id", ondelete="SET NULL"), nullable=True
    )
    previous_active_model_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("ml_model_registry.id", ondelete="SET NULL"), nullable=True
    )
    trigger_reason: Mapped[str] = mapped_column(String(200), nullable=False)
    verified_feedback_count_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    evaluation_metrics: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    evaluation_passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    deployment_status: Mapped[str] = mapped_column(
        String(40), default="awaiting_admin_approval", nullable=False, index=True
    )  # awaiting_admin_approval, deployed, rejected, rolled_back
    approved_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    admin_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
