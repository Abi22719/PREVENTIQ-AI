from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CounterfactualScenarioRun(Base):
    """Saved counterfactual & consequence simulation run with uncertainty & sensitivity analysis."""

    __tablename__ = "counterfactual_scenario_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scenario_name: Mapped[str] = mapped_column(String(160), nullable=False)
    scenario_type: Mapped[str] = mapped_column(
        String(60), nullable=False, index=True
    )  # baseline_continue_operating, inspect_equipment, replace_filter, inspect_fan, schedule_maintenance, custom
    baseline_parameters: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    input_parameters: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    documented_assumptions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    engineering_constraints: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    monte_carlo_iterations: Mapped[int] = mapped_column(Integer, default=300, nullable=False)
    estimated_outcomes: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    sensitivity_analysis: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    simulation_disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
