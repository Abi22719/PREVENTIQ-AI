from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.operations import SparePartInventory, WorkOrder
from app.schemas.operations import (
    ManagerWorkOrderActionRequest,
    SparePartCreateOrUpdate,
    SparePartOut,
    TechnicianAvailabilityOut,
    TechnicianAvailabilityUpdate,
    TechnicianWorkOrderUpdateRequest,
    WorkOrderCreateRequest,
    WorkOrderOut,
)
from app.services import operations_service


router = APIRouter(prefix="/operations", tags=["Module 17 - Maintenance Operations & Resource Planning"])


@router.get("/technicians", response_model=list[TechnicianAvailabilityOut])
def list_technicians(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return operations_service.list_technicians_with_availability(db)


@router.put("/technicians/{user_id}/availability", response_model=TechnicianAvailabilityOut)
def update_technician_availability(
    user_id: int,
    payload: TechnicianAvailabilityUpdate,
    _user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return operations_service.update_technician_availability(db, user_id, payload)


@router.get("/inventory", response_model=list[SparePartOut])
def list_spare_parts(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    operations_service.seed_operations_sample_data(db)
    return db.scalars(select(SparePartInventory).order_by(SparePartInventory.part_number)).all()


@router.put("/inventory", response_model=SparePartOut)
def upsert_spare_part(
    payload: SparePartCreateOrUpdate,
    _user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return operations_service.upsert_spare_part(db, payload)


@router.post("/work-orders", response_model=WorkOrderOut, status_code=status.HTTP_201_CREATED)
def create_work_order(
    payload: WorkOrderCreateRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return operations_service.create_work_order(db, payload, current_user.id)


@router.get("/work-orders", response_model=list[WorkOrderOut])
def list_work_orders(
    equipment_id: Optional[int] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(WorkOrder).order_by(WorkOrder.due_date.asc(), WorkOrder.created_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(WorkOrder.equipment_id == equipment_id)
    if status_filter:
        stmt = stmt.where(WorkOrder.status == status_filter)
    wos = list(db.scalars(stmt).all())
    return [operations_service.get_work_order_or_404(db, w.id) for w in wos]


@router.get("/work-orders/{work_order_id}", response_model=WorkOrderOut)
def get_work_order(
    work_order_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return operations_service.get_work_order_or_404(db, work_order_id)


@router.post("/work-orders/{work_order_id}/manager-action", response_model=WorkOrderOut)
def manager_action(
    work_order_id: int,
    payload: ManagerWorkOrderActionRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return operations_service.manager_work_order_action(db, work_order_id, payload, current_user.id)


@router.patch("/work-orders/{work_order_id}/technician-update", response_model=WorkOrderOut)
def technician_update(
    work_order_id: int,
    payload: TechnicianWorkOrderUpdateRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return operations_service.technician_update_work_order(db, work_order_id, payload, current_user.id)
