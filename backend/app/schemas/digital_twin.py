from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict


class DigitalTwinUpdateRequest(BaseModel):
    operating_parameters: Optional[dict[str, Any]] = None
    component_relationships: Optional[list[dict[str, Any]]] = None
    template_name: Optional[str] = None


class DigitalTwinSyncRequest(BaseModel):
    upload_id: Optional[int] = None
    stale_after_hours: float = 24.0


class EquipmentDigitalTwinOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    template_name: str
    twin_version: str
    operating_parameters: dict[str, Any]
    component_states: list[dict[str, Any]]
    component_relationships: list[dict[str, Any]]
    measured_values: dict[str, Any]
    estimated_values: dict[str, Any]
    simulated_values: dict[str, Any]
    sync_status: str
    sync_warnings: list[str]
    last_synced_at: Optional[datetime] = None
    last_upload_id: Optional[int] = None
    software_twin_disclaimer: str
    updated_at: datetime
