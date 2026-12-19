from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class MLModelRegistryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    version: str
    model_type: str
    equipment_category: str
    task_type: str
    feature_names: list[str]
    class_labels: list[str]
    training_metadata: dict[str, Any]
    evaluation_metrics: dict[str, Any]
    is_baseline: bool
    is_active: bool
    trained_at: datetime


class TrainIsolationForestRequest(BaseModel):
    name: str = Field(..., min_length=3, max_length=120)
    upload_id: int
    equipment_category: str = "AHU"
    contamination: float = Field(default=0.05, gt=0.001, le=0.45)
    n_estimators: int = Field(default=150, ge=20, le=500)


class TrainClassifierRequest(BaseModel):
    name: str = Field(..., min_length=3, max_length=120)
    equipment_category: str = "AHU"
    algorithm: Literal["xgboost_classifier", "random_forest_classifier"] = "xgboost_classifier"
    labeled_records: Optional[list[dict[str, Any]]] = None
    dataset_description: str = "Custom labeled HVAC diagnostic dataset"


class RunFaultDetectionRequest(BaseModel):
    upload_id: int
    anomaly_model_id: Optional[int] = None
    classifier_model_id: Optional[int] = None
    use_cleaned_data: bool = True


class AnomalyRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    detection_run_id: int
    equipment_id: int
    timestamp: datetime
    anomaly_score: float
    raw_decision_score: float
    is_anomaly: bool
    operating_condition: str
    classifier_prediction: Optional[str] = None
    classifier_confidence: Optional[float] = None
    distinction_note: str
    supporting_readings: dict[str, Any]
    missing_features_imputed: list[str]


class FaultDetectionRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    upload_id: int
    preprocessing_run_id: Optional[int] = None
    quality_report_id: Optional[int] = None
    anomaly_model_id: int
    classifier_model_id: Optional[int] = None
    overall_condition: str
    total_samples: int
    anomaly_count: int
    fault_prediction_count: int
    quality_score_at_run: Optional[float] = None
    summary: dict[str, Any]
    created_at: datetime
    anomalies: list[AnomalyRecordOut] = []


class ModelSelectionRecommendationOut(BaseModel):
    equipment_id: int
    equipment_category: str
    available_sensor_types: list[str]
    recommended_anomaly_model: Optional[MLModelRegistryOut] = None
    recommended_classifier_model: Optional[MLModelRegistryOut] = None
    selection_reason: str
