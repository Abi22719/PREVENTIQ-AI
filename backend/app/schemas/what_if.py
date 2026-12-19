from typing import Any, Optional
from pydantic import BaseModel, Field


class WhatIfEvaluateRequest(BaseModel):
    equipment_id: int
    horizon_days: int = Field(default=30, ge=1, le=365)
    delay_days: int = Field(default=14, ge=0, le=180)
    operating_temp_increase_c: float = Field(default=2.5, ge=-10.0, le=15.0)
    electricity_rate_per_kwh: float = Field(default=0.14, gt=0.01, le=2.0)


class WhatIfScenarioSummary(BaseModel):
    scenario_id: int
    scenario_name: str
    question_answered: str
    maintenance_action: str
    estimated_cost_usd: float
    cost_uncertainty_range_usd: list[float]
    estimated_downtime_hours: float
    estimated_energy_kwh: float
    expected_operational_impact: str
    risk_level: str
    risk_score: float
    assumptions: list[str]
    uncertainty_level: str
    is_simulated: bool = True


class WhatIfComparisonOut(BaseModel):
    equipment_id: int
    asset_id: str
    equipment_name: str
    current_operating_condition: dict[str, Any]
    lowest_cost_scenario: str
    lowest_downtime_scenario: str
    lowest_risk_scenario: str
    scenarios: list[WhatIfScenarioSummary]
    simulation_notice: str
