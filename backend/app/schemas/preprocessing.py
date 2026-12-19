from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


MissingStrategyType = Literal["ffill", "median", "mean", "zero", "drop"]
AggregationMethodType = Literal["mean", "median", "max", "min"]
ScalingMethodType = Literal["standard", "minmax", "robust", "none"]
RunModeType = Literal["train", "inference"]


class PipelineConfigSchema(BaseModel):
    use_cleaned_data: bool = True
    min_quality_score: float = Field(default=40.0, ge=0.0, le=100.0)
    missing_value_strategy: MissingStrategyType = "ffill"
    resample_rule: Optional[str] = Field(default="5min", max_length=20)
    aggregation_method: AggregationMethodType = "mean"
    rolling_windows: list[int] = Field(default_factory=lambda: [3, 6], min_length=1, max_length=6)
    include_rate_of_change: bool = True
    include_time_features: bool = True
    scaling_method: ScalingMethodType = "standard"


class PreprocessingPipelineCreate(BaseModel):
    name: str = Field(..., min_length=3, max_length=120)
    equipment_id: Optional[int] = None
    description: Optional[str] = Field(default=None, max_length=500)
    config: PipelineConfigSchema = Field(default_factory=PipelineConfigSchema)


class PreprocessingPipelineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    equipment_id: Optional[int] = None
    description: Optional[str] = None
    config: dict[str, Any]
    fitted_params: Optional[dict[str, Any]] = None
    feature_names: list[str] = []
    created_at: datetime
    updated_at: datetime


class ExecutePreprocessingRequest(BaseModel):
    pipeline_id: int
    upload_id: int
    mode: RunModeType = "train"
    enforce_quality_gate: bool = True


class PreprocessingRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    pipeline_id: int
    upload_id: int
    equipment_id: int
    quality_report_id: Optional[int] = None
    mode: str
    status: str
    input_rows: int
    output_rows: int
    feature_count: int
    quality_score_at_run: Optional[float] = None
    feature_metadata: list[dict[str, Any]] = []
    leakage_check_passed: bool
    leakage_check_details: dict[str, Any] = {}
    output_filepath: Optional[str] = None
    created_at: datetime


class EquipmentFeatureSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    run_id: int
    feature_count: int
    sample_count: int
    time_range_start: Optional[datetime] = None
    time_range_end: Optional[datetime] = None
    top_features: list[dict[str, Any]] = []
    summary_stats: dict[str, Any] = {}
    updated_at: datetime


class FeaturePreviewResponse(BaseModel):
    run_id: int
    columns: list[str]
    rows: list[dict[str, Any]]
    total_rows: int
