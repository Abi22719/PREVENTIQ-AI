from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class EdgeConnectivityUpdate(BaseModel):
    connectivity_status: Literal["online", "offline", "degraded"]
    internet_connected: bool
    sync_error_message: Optional[str] = None


class EdgeBufferReadingCreate(BaseModel):
    gateway_id: int
    equipment_id: int
    client_record_uuid: Optional[str] = Field(default=None, max_length=80)
    timestamp: Optional[datetime] = None
    sensor_name: str = Field(..., min_length=1, max_length=120)
    sensor_type: str = Field(..., min_length=1, max_length=60)
    unit: str = Field(default="unit", max_length=40)
    numeric_value: float


class EdgeGatewayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    gateway_code: str
    name: str
    equipment_id: Optional[int] = None
    connectivity_status: str
    internet_connected: bool
    last_heartbeat_at: Optional[datetime] = None
    last_successful_sync_at: Optional[datetime] = None
    local_equipment_status: str
    sync_error_message: Optional[str] = None
    buffered_count: int = 0
    pending_sync_count: int = 0
    local_alerts_count: int = 0
    created_at: datetime


class OfflineSensorBufferOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    gateway_id: int
    equipment_id: int
    client_record_uuid: str
    timestamp: datetime
    sensor_name: str
    sensor_type: str
    unit: str
    numeric_value: float
    local_anomaly_flag: bool
    local_alert_message: Optional[str] = None
    sync_status: str
    conflict_note: Optional[str] = None
    created_at: datetime
    synced_at: Optional[datetime] = None


class EdgeSyncLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    gateway_id: int
    records_attempted: int
    records_synced: int
    duplicates_skipped: int
    conflicts_detected: int
    status: str
    error_detail: Optional[str] = None
    synced_at: datetime
