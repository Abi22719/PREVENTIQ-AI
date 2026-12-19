from datetime import date, datetime, timezone
from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MaintenanceOptimizationRun(Base):
    """
    Multi-objective maintenance optimization run combining predictive, causal, and
    simulation evidence using OR-Tools. Requires explicit human approval before action.
    """

    __tablename__ = "maintenance_optimization_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    detection_run_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("fault_detection_runs.id", ondelete="SET NULL"), nullable=True
    )
    causal_investigation_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("causal_investigations.id", ondelete="SET NULL"), nullable=True
    )
    equipment_criticality: Mapped[str] = mapped_column(
        String(30), default="high", nullable=False
    )  # low, medium, high, critical
    maintenance_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    budget_limit_usd: Mapped[float] = mapped_column(Float, default=2500.0, nullable=False)
    max_technician_hours: Mapped[float] = mapped_column(Float, default=8.0, nullable=False)
    objective_weights: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    solver_used: Mapped[str] = mapped_column(String(80), default="OR-Tools MILP (SCIP/CBC)", nullable=False)
    recommended_option_code: Mapped[str] = mapped_column(String(60), nullable=False)
    approval_status: Mapped[str] = mapped_column(
        String(40), default="pending_human_approval", nullable=False, index=True
    )  # pending_human_approval, approved, rejected
    approved_option_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    approved_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    assumptions_and_estimates: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    safety_notice: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    options: Mapped[list["MaintenanceOptimizationOption"]] = relationship(
        "MaintenanceOptimizationOption", back_populates="optimization_run", cascade="all, delete-orphan"
    )


class MaintenanceOptimizationOption(Base):
    """Evaluated candidate maintenance option with multi-objective metrics & ranking explanation."""

    __tablename__ = "maintenance_optimization_options"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    optimization_run_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("maintenance_optimization_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    option_code: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_downtime_hours: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_energy_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_residual_risk: Mapped[float] = mapped_column(Float, nullable=False)
    required_technician_hours: Mapped[float] = mapped_column(Float, nullable=False)
    feasible_under_constraints: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    constraint_violations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    weighted_objective_score: Mapped[float] = mapped_column(Float, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    is_solver_optimal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ranking_explanation: Mapped[str] = mapped_column(Text, nullable=False)

    optimization_run: Mapped["MaintenanceOptimizationRun"] = relationship(
        "MaintenanceOptimizationRun", back_populates="options"
    )
