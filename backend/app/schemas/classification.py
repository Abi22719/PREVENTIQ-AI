from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


KnownFaultCategory = Literal[
    "normal",
    "filter_restriction",
    "fan_degradation",
    "stuck_damper",
    "valve_malfunction",
    "coil_performance_issue",
    "sensor_malfunction",
    "unknown_pattern_new_fault",
    "false_alarm_normal_operation",
]


class RunOpenSetClassificationRequest(BaseModel):
    detection_run_id: int
    confidence_threshold: float = Field(default=0.55, ge=0.2, le=0.95)
    distance_multiplier: float = Field(default=1.45, ge=1.0, le=5.0)
    include_normal_records: bool = False


class TechnicianConfirmFaultRequest(BaseModel):
    technician_confirmed_fault: str = Field(..., min_length=2, max_length=80)
    investigation_status: Literal["confirmed", "unknown_archived", "dismissed"] = "confirmed"
    technician_notes: Optional[str] = Field(default=None, max_length=2000)


class FaultInvestigationCaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    detection_run_id: Optional[int] = None
    anomaly_record_id: Optional[int] = None
    equipment_id: int
    model_id: Optional[int] = None
    timestamp: datetime
    predicted_fault_category: str
    is_open_set_unknown: bool
    open_set_reason: Optional[str] = None
    confidence_score: float
    distance_to_known_centroid: Optional[float] = None
    class_probabilities: dict[str, float]
    supporting_evidence: list[dict[str, Any]]
    model_limitations: list[str]
    sensor_snapshot: dict[str, Any]
    investigation_status: str
    technician_confirmed_fault: Optional[str] = None
    technician_notes: Optional[str] = None
    confirmed_by: Optional[int] = None
    confirmed_at: Optional[datetime] = None
    created_at: datetime
