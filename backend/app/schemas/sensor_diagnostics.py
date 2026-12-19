from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class RunSensorDiagnosticsRequest(BaseModel):
    equipment_id: int
    upload_id: Optional[int] = None


class SensorDiagnosticAssessmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    upload_id: Optional[int] = None
    sensor_name: str
    sensor_type: str
    sensor_status: str
    equipment_status: str
    failure_classification: str
    detected_issue: str
    supporting_evidence: list[str]
    diagnostic_confidence: float
    recommended_verification_steps: list[str]
    sensor_fault_disclaimer: str
    created_at: datetime
