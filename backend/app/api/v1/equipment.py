from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.equipment import MaintenanceRecord
from app.schemas.equipment import (
    ComponentCreate,
    ComponentOut,
    ComponentUpdate,
    EquipmentCreate,
    EquipmentDetailOut,
    EquipmentListResponse,
    EquipmentUpdate,
    MaintenanceCreate,
    MaintenanceOut,
)
from app.services import equipment_service


router = APIRouter(prefix="/equipment", tags=["Module 02 - Equipment & Asset Management"])


@router.get("", response_model=EquipmentListResponse)
def list_equipment(
    q: Optional[str] = Query(default=None, description="Search by name, asset ID, manufacturer, model, or location"),
    category: Optional[str] = Query(default=None),
    operating_status: Optional[str] = Query(default=None),
    include_archived: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return equipment_service.list_equipment(
        db=db,
        q=q,
        category=category,
        operating_status=operating_status,
        include_archived=include_archived,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=EquipmentDetailOut, status_code=status.HTTP_201_CREATED)
def register_equipment(
    payload: EquipmentCreate,
    current_user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return equipment_service.create_equipment(db, payload, current_user.id)


@router.get("/{equipment_id}", response_model=EquipmentDetailOut)
def get_equipment_detail(
    equipment_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return equipment_service.get_equipment_detail(db, equipment_id)


@router.put("/{equipment_id}", response_model=EquipmentDetailOut)
def update_equipment(
    equipment_id: int,
    payload: EquipmentUpdate,
    _user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return equipment_service.update_equipment(db, equipment_id, payload)


@router.post("/{equipment_id}/archive", response_model=EquipmentDetailOut)
def archive_equipment(
    equipment_id: int,
    _user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return equipment_service.archive_equipment(db, equipment_id)


@router.post("/{equipment_id}/restore", response_model=EquipmentDetailOut)
def restore_equipment(
    equipment_id: int,
    _user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return equipment_service.restore_equipment(db, equipment_id)


@router.post("/{equipment_id}/components", response_model=ComponentOut, status_code=status.HTTP_201_CREATED)
def add_component(
    equipment_id: int,
    payload: ComponentCreate,
    _user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return equipment_service.add_component(db, equipment_id, payload)


@router.put("/{equipment_id}/components/{component_id}", response_model=ComponentOut)
def update_component(
    equipment_id: int,
    component_id: int,
    payload: ComponentUpdate,
    _user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return equipment_service.update_component(db, equipment_id, component_id, payload)


@router.delete("/{equipment_id}/components/{component_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_component(
    equipment_id: int,
    component_id: int,
    _user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    equipment_service.delete_component(db, equipment_id, component_id)


@router.get("/{equipment_id}/maintenance", response_model=list[MaintenanceOut])
def list_maintenance_records(
    equipment_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    equipment_service.get_equipment_or_404(db, equipment_id)
    return db.scalars(
        select(MaintenanceRecord)
        .where(MaintenanceRecord.equipment_id == equipment_id)
        .order_by(MaintenanceRecord.performed_at.desc())
    ).all()


@router.post("/{equipment_id}/maintenance", response_model=MaintenanceOut, status_code=status.HTTP_201_CREATED)
def add_maintenance_record(
    equipment_id: int,
    payload: MaintenanceCreate,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return equipment_service.add_maintenance_record(db, equipment_id, payload, current_user.id)
