from datetime import date, datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


WorkOrderPriority = Literal["low", "medium", "high", "critical"]
WorkOrderStatus = Literal["Open", "Assigned", "In Progress", "Completed", "Cancelled"]


class TechnicianAvailabilityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    is_available: bool
    available_hours_per_week: float
    skills: list[str]
    current_shift: str
    updated_at: datetime
    user_name: Optional[str] = None
    user_email: Optional[str] = None


class TechnicianAvailabilityUpdate(BaseModel):
    is_available: Optional[bool] = None
    available_hours_per_week: Optional[float] = Field(default=None, ge=0.0, le=80.0)
    skills: Optional[list[str]] = None
    current_shift: Optional[str] = None


class SparePartOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    part_number: str
    name: str
    component_type: str
    quantity_on_hand: int
    reorder_level: int
    unit_cost_usd: float
    location: str
    updated_at: datetime


class SparePartCreateOrUpdate(BaseModel):
    part_number: str = Field(..., min_length=2, max_length=60)
    name: str = Field(..., min_length=2, max_length=150)
    component_type: str = Field(..., min_length=2, max_length=40)
    quantity_on_hand: int = Field(..., ge=0)
    reorder_level: int = Field(default=2, ge=0)
    unit_cost_usd: float = Field(default=0.0, ge=0.0)
    location: str = "Central Maintenance Crib"


class WorkOrderCreateRequest(BaseModel):
    equipment_id: int
    optimization_run_id: Optional[int] = None
    suspected_issue: str = Field(..., min_length=3, max_length=200)
    recommended_action: str = Field(..., min_length=3)
    priority: WorkOrderPriority = "medium"
    due_date: date
    scheduled_start: Optional[datetime] = None
    scheduled_end: Optional[datetime] = None


class ManagerWorkOrderActionRequest(BaseModel):
    action: Literal["approve", "reject", "reschedule", "assign", "cancel"]
    assigned_technician_id: Optional[int] = None
    due_date: Optional[date] = None
    scheduled_start: Optional[datetime] = None
    scheduled_end: Optional[datetime] = None
    part_allocations: Optional[list[dict[str, int]]] = None  # [{"part_id": 1, "quantity": 2}]
    note: str = ""


class TechnicianWorkOrderUpdateRequest(BaseModel):
    status: Optional[Literal["In Progress", "Completed"]] = None
    technician_notes: Optional[str] = None
    findings: Optional[str] = None


class WorkOrderAuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    work_order_id: int
    actor_user_id: Optional[int] = None
    action: str
    previous_state: dict[str, Any]
    new_state: dict[str, Any]
    note: str
    created_at: datetime


class WorkOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    work_order_code: str
    equipment_id: int
    optimization_run_id: Optional[int] = None
    assigned_technician_id: Optional[int] = None
    approved_by: Optional[int] = None
    suspected_issue: str
    recommended_action: str
    priority: str
    status: str
    manager_approval_status: str
    due_date: date
    scheduled_start: Optional[datetime] = None
    scheduled_end: Optional[datetime] = None
    technician_notes: Optional[str] = None
    findings: Optional[str] = None
    parts_allocated: list[dict[str, Any]]
    maintenance_record_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    audit_logs: list[WorkOrderAuditLogOut] = []
