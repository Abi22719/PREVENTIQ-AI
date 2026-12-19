from datetime import date, datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


EquipmentCategoryType = Literal["AHU", "chiller", "cooling tower", "pump", "fan", "motor"]
OperatingStatusType = Literal["operational", "standby", "maintenance", "fault", "archived"]
ComponentType = Literal["filter", "coil", "damper", "fan", "valve", "sensor"]
ComponentStatusType = Literal["healthy", "warning", "critical", "replaced"]
MaintenanceType = Literal["preventive", "corrective", "inspection", "calibration"]
MaintenanceStatusType = Literal["completed", "scheduled", "in_progress"]


class ComponentCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    component_type: ComponentType
    manufacturer: Optional[str] = Field(default=None, max_length=120)
    model: Optional[str] = Field(default=None, max_length=120)
    status: ComponentStatusType = "healthy"
    installed_at: Optional[date] = None
    notes: Optional[str] = None


class ComponentUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    component_type: Optional[ComponentType] = None
    manufacturer: Optional[str] = Field(default=None, max_length=120)
    model: Optional[str] = Field(default=None, max_length=120)
    status: Optional[ComponentStatusType] = None
    installed_at: Optional[date] = None
    last_inspected_at: Optional[datetime] = None
    notes: Optional[str] = None


class ComponentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    name: str
    component_type: str
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    status: str
    installed_at: Optional[date] = None
    last_inspected_at: Optional[datetime] = None
    notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class MaintenanceCreate(BaseModel):
    component_id: Optional[int] = None
    maintenance_type: MaintenanceType = "preventive"
    title: str = Field(..., min_length=3, max_length=160)
    description: Optional[str] = None
    performed_at: Optional[datetime] = None
    next_due_at: Optional[date] = None
    status: MaintenanceStatusType = "completed"


class MaintenanceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    component_id: Optional[int] = None
    performed_by: Optional[int] = None
    maintenance_type: str
    title: str
    description: Optional[str] = None
    performed_at: datetime
    next_due_at: Optional[date] = None
    status: str
    created_at: datetime


class EquipmentCreate(BaseModel):
    asset_id: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=150)
    category: EquipmentCategoryType
    manufacturer: str = Field(..., min_length=1, max_length=120)
    model: str = Field(..., min_length=1, max_length=120)
    serial_number: Optional[str] = Field(default=None, max_length=120)
    location: str = Field(..., min_length=2, max_length=200)
    installation_date: date
    operating_status: OperatingStatusType = "operational"
    specifications: Optional[dict[str, Any]] = None
    notes: Optional[str] = None
    components: list[ComponentCreate] = Field(default_factory=list)

    @field_validator("asset_id")
    @classmethod
    def normalize_asset_id(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if not cleaned:
            raise ValueError("Asset ID cannot be empty")
        return cleaned


class EquipmentUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    category: Optional[EquipmentCategoryType] = None
    manufacturer: Optional[str] = Field(default=None, min_length=1, max_length=120)
    model: Optional[str] = Field(default=None, min_length=1, max_length=120)
    serial_number: Optional[str] = Field(default=None, max_length=120)
    location: Optional[str] = Field(default=None, min_length=2, max_length=200)
    installation_date: Optional[date] = None
    operating_status: Optional[OperatingStatusType] = None
    specifications: Optional[dict[str, Any]] = None
    notes: Optional[str] = None


class EquipmentSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: str
    name: str
    category: str
    manufacturer: str
    model: str
    serial_number: Optional[str] = None
    location: str
    installation_date: date
    operating_status: str
    is_archived: bool
    created_at: datetime
    updated_at: datetime
    component_count: int = 0
    upload_count: int = 0
    latest_quality_score: Optional[float] = None


class LinkedSensorUploadSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_filename: str
    file_format: str
    status: str
    row_count_raw: int
    row_count_valid: int
    row_count_invalid: int
    created_at: datetime


class EquipmentDetailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: str
    name: str
    category: str
    manufacturer: str
    model: str
    serial_number: Optional[str] = None
    location: str
    installation_date: date
    operating_status: str
    is_archived: bool
    specifications: Optional[dict[str, Any]] = None
    notes: Optional[str] = None
    created_by: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    components: list[ComponentOut] = []
    maintenance_records: list[MaintenanceOut] = []
    sensor_uploads: list[LinkedSensorUploadSummary] = []
    latest_quality_score: Optional[float] = None
    latest_trust_grade: Optional[str] = None
    feature_summary: Optional[dict[str, Any]] = None
    lifecycle_summary: dict[str, Any] = {}


class EquipmentListResponse(BaseModel):
    items: list[EquipmentSummaryOut]
    total: int
    page: int
    page_size: int
    total_pages: int
