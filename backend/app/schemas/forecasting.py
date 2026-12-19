from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field


class GenerateForecastRequest(BaseModel):
    equipment_id: int
    upload_id: Optional[int] = None
    target_sensor: str = Field(..., min_length=1, max_length=120)
    horizon_steps: int = Field(default=12, ge=1, le=96)
    step_minutes: int = Field(default=15, ge=1, le=1440)
    critical_upper_threshold: Optional[float] = None
    critical_lower_threshold: Optional[float] = None


class SensorForecastRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    upload_id: Optional[int] = None
    quality_report_id: Optional[int] = None
    forecast_version: str
    target_sensor: str
    horizon_steps: int
    step_minutes: int
    baseline_mean: float
    baseline_std: float
    current_value: float
    degradation_slope_per_hour: float
    risk_trend: str
    rul_supported: bool
    rul_estimate_hours: Optional[float] = None
    rul_confidence_interval: Optional[dict[str, Any]] = None
    rul_limitation_note: str
    data_quality_score: Optional[float] = None
    insufficient_history: bool
    limitations: list[str]
    forecast_points: list[dict[str, Any]]
    evaluation_metrics: dict[str, Any]
    created_at: datetime
