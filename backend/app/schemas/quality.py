from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field


class QualityThresholdCreateOrUpdate(BaseModel):
    equipment_id: Optional[int] = None
    sensor_type: str = Field(..., min_length=2, max_length=60)
    expected_unit: str = Field(..., min_length=1, max_length=40)
    min_valid: float
    max_valid: float
    zscore_threshold: float = Field(default=3.5, gt=0.5, le=20.0)
    iqr_multiplier: float = Field(default=1.5, gt=0.5, le=10.0)
    stuck_window_min_points: int = Field(default=5, ge=2, le=500)
    stuck_tolerance: float = Field(default=0.0001, ge=0.0)
    sudden_shift_sigma: float = Field(default=4.0, gt=1.0, le=20.0)
    drift_slope_threshold: float = Field(default=0.05, gt=0.0)
    max_gap_seconds: int = Field(default=900, ge=10)


class QualityThresholdOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: Optional[int] = None
    sensor_type: str
    expected_unit: str
    min_valid: float
    max_valid: float
    zscore_threshold: float
    iqr_multiplier: float
    stuck_window_min_points: int
    stuck_tolerance: float
    sudden_shift_sigma: float
    drift_slope_threshold: float
    max_gap_seconds: int
    updated_at: datetime


class SensorQualityScoreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sensor_name: str
    sensor_type: str
    unit: str
    quality_score: float
    missing_rate: float
    outlier_rate: float
    stuck_segments: int
    shift_events: int
    drift_detected: bool
    unit_consistent: bool
    range_violations: int
    stats: dict[str, Any] = {}


class QualityWarningOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sensor_name: str
    warning_type: str
    severity: str
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    affected_count: int
    reason: str
    is_potential_fault: bool
    diagnostic_note: str
    details: dict[str, Any] = {}


class QualityReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    upload_id: int
    equipment_id: int
    overall_score: float
    trust_grade: str
    completeness_score: float
    consistency_score: float
    validity_score: float
    timeliness_score: float
    stability_score: float
    total_warnings: int
    summary: dict[str, Any] = {}
    score_breakdown: dict[str, Any] = {}
    analyzed_at: datetime
    sensor_scores: list[SensorQualityScoreOut] = []
    warnings: list[QualityWarningOut] = []


class CleanedReadingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    timestamp: datetime
    sensor_name: str
    sensor_type: str
    unit: str
    original_value: Optional[float] = None
    cleaned_value: Optional[float] = None
    cleaning_action: str
    quality_flag: str


class PredictiveQualityContextOut(BaseModel):
    equipment_id: int
    has_quality_report: bool
    report_id: Optional[int] = None
    upload_id: Optional[int] = None
    overall_score: Optional[float] = None
    trust_grade: Optional[str] = None
    trusted_for_diagnosis: bool
    minimum_recommended_score: float = 60.0
    total_warnings: int = 0
    potential_fault_warnings: int = 0
    sensor_scores: list[SensorQualityScoreOut] = []
    warnings: list[QualityWarningOut] = []
    advisory_message: str
