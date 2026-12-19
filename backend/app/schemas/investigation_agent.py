from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict


class RunInvestigationAgentRequest(BaseModel):
    equipment_id: int
    detection_run_id: Optional[int] = None


class FailureInvestigationReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    equipment_name: Optional[str] = None
    asset_id: Optional[str] = None
    detection_run_id: Optional[int] = None
    status: str
    detected_abnormality: str
    abnormal_readings: dict[str, Any]
    historical_operating_conditions: dict[str, Any]
    possible_causes: list[dict[str, Any]]
    missing_evidence: list[str]
    historical_incidents_used: list[dict[str, Any]]
    investigation_confidence_label: str
    investigation_confidence_score: float
    recommended_inspections: list[str]
    suggested_next_actions: list[str]
    hypothesis_disclaimer: str
    created_at: datetime
