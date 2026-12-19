from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


ScenarioType = Literal[
    "baseline_continue_operating",
    "inspect_equipment",
    "replace_filter",
    "inspect_fan",
    "schedule_maintenance",
    "custom",
]


class RunCounterfactualRequest(BaseModel):
    equipment_id: int
    scenario_name: Optional[str] = Field(default=None, max_length=160)
    scenario_type: ScenarioType = "replace_filter"
    horizon_days: int = Field(default=30, ge=1, le=365)
    operating_hours_per_day: float = Field(default=14.0, ge=1.0, le=24.0)
    electricity_rate_per_kwh: float = Field(default=0.14, gt=0.01, le=2.0)
    baseline_power_kw: Optional[float] = Field(default=None, gt=0.1, le=2000.0)
    degradation_growth_rate_per_week: float = Field(default=0.025, ge=0.0, le=0.25)
    intervention_cost_usd: Optional[float] = Field(default=None, ge=0.0)
    planned_downtime_hours: Optional[float] = Field(default=None, ge=0.0, le=240.0)
    power_reduction_fraction: Optional[float] = Field(default=None, ge=-0.2, le=0.5)
    monte_carlo_iterations: int = Field(default=300, ge=50, le=2000)


class CompareScenariosRequest(BaseModel):
    equipment_id: int
    scenario_types: list[ScenarioType] = Field(
        default_factory=lambda: [
            "baseline_continue_operating",
            "inspect_equipment",
            "replace_filter",
            "inspect_fan",
            "schedule_maintenance",
        ]
    )
    horizon_days: int = Field(default=30, ge=1, le=365)
    electricity_rate_per_kwh: float = Field(default=0.14, gt=0.01, le=2.0)
    monte_carlo_iterations: int = Field(default=300, ge=50, le=2000)


class CounterfactualScenarioRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    scenario_name: str
    scenario_type: str
    baseline_parameters: dict[str, Any]
    input_parameters: dict[str, Any]
    documented_assumptions: list[str]
    engineering_constraints: dict[str, Any]
    monte_carlo_iterations: int
    estimated_outcomes: dict[str, Any]
    sensitivity_analysis: list[dict[str, Any]]
    is_simulated: bool
    simulation_disclaimer: str
    created_at: datetime
