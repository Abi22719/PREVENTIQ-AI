from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


RecommendationDecision = Literal["accepted", "rejected", "postponed"]
OutcomeStatus = Literal["improved", "persisted", "returned", "inconclusive", "auto"]


class CreateOutcomeFeedbackRequest(BaseModel):
    equipment_id: int
    work_order_id: Optional[int] = None
    optimization_run_id: Optional[int] = None
    investigation_case_id: Optional[int] = None
    recommendation_decision: RecommendationDecision = "accepted"
    original_predicted_fault: Optional[str] = None
    technician_confirmed_fault: Optional[str] = None
    maintenance_action_taken: str = ""
    replaced_components: list[str] = Field(default_factory=list)
    before_readings: dict[str, float] = Field(default_factory=dict)
    after_readings: dict[str, float] = Field(default_factory=dict)
    outcome_status: OutcomeStatus = "auto"
    notes: str = ""


class VerifyFeedbackGroundTruthRequest(BaseModel):
    verified_fault_label: str = Field(..., min_length=2, max_length=80)
    outcome_status: Optional[Literal["improved", "persisted", "returned", "inconclusive"]] = None
    notes: Optional[str] = None


class MaintenanceOutcomeFeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    work_order_id: Optional[int] = None
    optimization_run_id: Optional[int] = None
    investigation_case_id: Optional[int] = None
    recommendation_decision: str
    original_predicted_fault: Optional[str] = None
    technician_confirmed_fault: Optional[str] = None
    is_ground_truth_verified: bool
    verified_by: Optional[int] = None
    verified_at: Optional[datetime] = None
    maintenance_action_taken: str
    replaced_components: list[str]
    before_readings: dict[str, float]
    after_readings: dict[str, float]
    outcome_status: str
    notes: str
    created_at: datetime


class TriggerRetrainingRequest(BaseModel):
    equipment_id: Optional[int] = None
    base_model_id: Optional[int] = None
    trigger_reason: str = Field(default="Scheduled retraining with verified field outcomes", max_length=200)
    min_f1_threshold: float = Field(default=0.75, ge=0.1, le=1.0)


class AdminModelDecisionRequest(BaseModel):
    decision: Literal["deploy", "reject"]
    admin_notes: str = ""


class ModelRetrainingRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    base_model_id: Optional[int] = None
    candidate_model_id: Optional[int] = None
    previous_active_model_id: Optional[int] = None
    trigger_reason: str
    verified_feedback_count_used: int
    evaluation_metrics: dict[str, Any]
    evaluation_passed: bool
    deployment_status: str
    approved_by: Optional[int] = None
    approved_at: Optional[datetime] = None
    admin_notes: Optional[str] = None
    created_at: datetime


class ContinuousLearningDashboardOut(BaseModel):
    total_feedback_records: int
    verified_ground_truth_count: int
    unverified_feedback_count: int
    sufficient_labels_for_rates: bool
    false_alarm_rate: Optional[float] = None
    missed_detection_rate: Optional[float] = None
    confirmed_diagnosis_rate: Optional[float] = None
    outcome_breakdown: dict[str, int]
    decision_breakdown: dict[str, int]
    active_classifier_version: Optional[str] = None
    ground_truth_policy_note: str
