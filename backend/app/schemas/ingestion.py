from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict


class DetectedColumnSchema(BaseModel):
    column_name: str
    role: str  # "timestamp", "sensor", "metadata"
    sensor_type: Optional[str] = None
    detected_unit: Optional[str] = None
    confidence: float = 1.0
    sample_values: list[Any] = []
    valid_count: int = 0
    invalid_count: int = 0


class ValidationIssueItem(BaseModel):
    row_index: int
    column: Optional[str] = None
    issue_type: str
    message: str
    raw_value: Optional[str] = None


class IngestionPreviewResponse(BaseModel):
    preview_upload_id: int
    equipment_id: int
    equipment_name: str
    original_filename: str
    file_format: str
    file_size_bytes: int
    detected_timestamp_column: Optional[str] = None
    detected_columns: list[DetectedColumnSchema]
    row_count_raw: int
    reading_count_total: int
    reading_count_valid: int
    reading_count_invalid: int
    reading_count_duplicates: int
    missing_timestamps_count: int
    errors: list[str] = []
    warnings: list[str] = []
    issue_samples: list[ValidationIssueItem] = []
    sample_rows: list[dict[str, Any]] = []
    can_import: bool = True


class SensorUploadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    uploaded_by: int
    original_filename: str
    stored_filepath: str
    file_format: str
    file_size_bytes: int
    file_hash_sha256: str
    status: str
    row_count_raw: int
    row_count_valid: int
    row_count_invalid: int
    row_count_duplicates: int
    missing_timestamps_count: int
    detected_timestamp_column: Optional[str] = None
    detected_schema: dict[str, Any] = {}
    validation_report: dict[str, Any] = {}
    created_at: datetime
    imported_at: Optional[datetime] = None


class SensorReadingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    upload_id: int
    equipment_id: int
    row_index: int
    timestamp: Optional[datetime] = None
    raw_timestamp: Optional[str] = None
    sensor_name: str
    sensor_type: str
    unit: str
    raw_value: Optional[str] = None
    numeric_value: Optional[float] = None
    is_valid: bool
    is_duplicate: bool
    validation_issue: Optional[str] = None


class SensorReadingsPage(BaseModel):
    items: list[SensorReadingOut]
    total: int
    page: int
    page_size: int
