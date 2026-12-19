from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field


class CalibrateSimulationRequest(BaseModel):
    equipment_id: int
    calibration_upload_id: int
    target_sensor: str = Field(..., min_length=1, max_length=120)
    driver_sensor: Optional[str] = None
    notes: str = ""


class ValidateSimulationRequest(BaseModel):
    equipment_id: int
    validation_upload_id: int
    target_sensor: str = Field(..., min_length=1, max_length=120)
    calibration_version_id: Optional[int] = None
    driver_sensor: Optional[str] = None
    max_acceptable_mape_pct: float = Field(default=15.0, gt=0.5, le=100.0)


class CalibrationParameterVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    version_tag: str
    target_sensor: str
    calibration_upload_id: Optional[int] = None
    calibration_time_start: Optional[datetime] = None
    calibration_time_end: Optional[datetime] = None
    parameters: dict[str, Any]
    calibration_error_metrics: dict[str, Any]
    notes: str
    is_active: bool
    created_at: datetime


class SimulationValidationReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    calibration_version_id: Optional[int] = None
    validation_upload_id: int
    validation_time_start: Optional[datetime] = None
    validation_time_end: Optional[datetime] = None
    target_sensor: str
    mae: float
    rmse: float
    mape_pct: Optional[float] = None
    sample_count: int
    validation_status: str
    independent_split_verified: bool
    comparison_series: list[dict[str, Any]]
    uncertainty_and_limitations: list[str]
    validation_disclaimer: str
    created_at: datetime
