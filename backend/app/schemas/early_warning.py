from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class EarlyWarningConfigUpdate(BaseModel):
    equipment_id: Optional[int] = None
    criticality: Literal["low", "medium", "high", "critical"] = "medium"
    attention_anomaly_rate: float = Field(default=0.05, gt=0.0, le=0.5)
    warning_anomaly_rate: float = Field(default=0.15, gt=0.0, le=0.8)
    critical_anomaly_rate: float = Field(default=0.30, gt=0.0, le=1.0)
    trend_slope_threshold: float = Field(default=0.15, gt=0.0)
    repeated_anomaly_window_count: int = Field(default=3, ge=1, le=50)


class EarlyWarningConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: Optional[int] = None
    criticality: str
    attention_anomaly_rate: float
    warning_anomaly_rate: float
    critical_anomaly_rate: float
    trend_slope_threshold: float
    repeated_anomaly_window_count: int
    updated_at: datetime


class EvaluateEarlyWarningRequest(BaseModel):
    equipment_id: int


class EarlyWarningAlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    equipment_name: Optional[str] = None
    warning_level: str
    detected_abnormality: str
    supporting_evidence: list[str]
    recommended_action: str
    alert_status: str
    escalation_level: int
    acknowledged_by: Optional[int] = None
    acknowledged_at: Optional[datetime] = None
    detected_at: datetime
    created_at: datetime
