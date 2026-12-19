from datetime import date, datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


CriticalityType = Literal["low", "medium", "high", "critical"]


class ObjectiveWeightsSchema(BaseModel):
    cost: float = Field(default=0.25, ge=0.0, le=1.0)
    downtime: float = Field(default=0.20, ge=0.0, le=1.0)
    energy: float = Field(default=0.25, ge=0.0, le=1.0)
    risk: float = Field(default=0.30, ge=0.0, le=1.0)


class RunOptimizationRequest(BaseModel):
    equipment_id: int
    detection_run_id: Optional[int] = None
    causal_investigation_id: Optional[int] = None
    equipment_criticality: CriticalityType = "high"
    maintenance_deadline: Optional[date] = None
    budget_limit_usd: float = Field(default=2500.0, ge=0.0)
    max_technician_hours: float = Field(default=8.0, ge=0.5, le=200.0)
    weights: ObjectiveWeightsSchema = Field(default_factory=ObjectiveWeightsSchema)


class ApproveOptimizationRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    selected_option_code: Optional[str] = None
    comment: Optional[str] = None


class MaintenanceOptimizationOptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    option_code: str
    title: str
    estimated_cost_usd: float
    estimated_downtime_hours: float
    estimated_energy_kwh: float
    estimated_residual_risk: float
    required_technician_hours: float
    feasible_under_constraints: bool
    constraint_violations: list[str]
    weighted_objective_score: float
    rank: int
    is_solver_optimal: bool
    ranking_explanation: str


class MaintenanceOptimizationRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    detection_run_id: Optional[int] = None
    causal_investigation_id: Optional[int] = None
    equipment_criticality: str
    maintenance_deadline: Optional[date] = None
    budget_limit_usd: float
    max_technician_hours: float
    objective_weights: dict[str, float]
    solver_used: str
    recommended_option_code: str
    approval_status: str
    approved_option_code: Optional[str] = None
    approved_by: Optional[int] = None
    approved_at: Optional[datetime] = None
    assumptions_and_estimates: list[str]
    safety_notice: str
    created_at: datetime
    options: list[MaintenanceOptimizationOptionOut] = []
