from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict


class GenerateExplainabilityRequest(BaseModel):
    detection_run_id: Optional[int] = None
    investigation_case_id: Optional[int] = None
    model_id: Optional[int] = None


class ExplainabilityReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    detection_run_id: Optional[int] = None
    investigation_case_id: Optional[int] = None
    equipment_id: int
    model_id: int
    model_version: str
    dataset_description: str
    training_date: datetime
    global_feature_importance: list[dict[str, Any]]
    local_explanations: list[dict[str, Any]]
    evaluation_metrics: dict[str, Any]
    feedback_tracking: dict[str, Any]
    model_disagreement_detected: bool
    disagreement_details: dict[str, Any]
    reliability_panel: dict[str, Any]
    non_causal_disclaimer: str
    created_at: datetime
