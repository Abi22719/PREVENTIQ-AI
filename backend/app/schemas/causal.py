from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class CausalRuleCreateOrUpdate(BaseModel):
    rule_code: str = Field(..., min_length=3, max_length=60)
    name: str = Field(..., min_length=3, max_length=160)
    target_component_type: Literal["filter", "fan", "coil", "damper", "valve", "sensor"]
    fault_hypothesis_title: str = Field(..., min_length=5, max_length=200)
    description: str = Field(..., min_length=5)
    rule_conditions: list[dict[str, Any]]
    contradicting_conditions: list[dict[str, Any]] = Field(default_factory=list)
    distinguishing_measurements: list[str]
    assumptions: list[str]
    is_active: bool = True


class CausalRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rule_code: str
    name: str
    target_component_type: str
    fault_hypothesis_title: str
    description: str
    rule_conditions: list[dict[str, Any]]
    contradicting_conditions: list[dict[str, Any]]
    distinguishing_measurements: list[str]
    assumptions: list[str]
    is_active: bool
    updated_at: datetime


class RunCausalInvestigationRequest(BaseModel):
    equipment_id: int
    detection_run_id: Optional[int] = None
    investigation_case_id: Optional[int] = None


class CausalHypothesisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    causal_investigation_id: int
    rule_code: str
    component_type: str
    hypothesis_title: str
    plausibility_score: float
    rank: int
    causal_pathway: list[str]
    supporting_evidence: list[str]
    contradicting_evidence: list[str]
    distinguishing_measurements: list[str]
    assumptions: list[str]
    technician_status: str
    technician_comment: Optional[str] = None
    reviewed_by: Optional[int] = None
    reviewed_at: Optional[datetime] = None


class CausalInvestigationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    detection_run_id: Optional[int] = None
    investigation_case_id: Optional[int] = None
    trigger_summary: str
    rules_evaluated_count: int
    assumptions_applied: list[str]
    non_causal_notice: str
    created_at: datetime
    hypotheses: list[CausalHypothesisOut] = []


class ReviewHypothesisRequest(BaseModel):
    technician_status: Literal["confirmed", "rejected", "proposed"]
    technician_comment: Optional[str] = Field(default=None, max_length=2000)
