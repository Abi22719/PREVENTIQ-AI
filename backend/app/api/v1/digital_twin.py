from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.schemas.digital_twin import (
    DigitalTwinSyncRequest,
    DigitalTwinUpdateRequest,
    EquipmentDigitalTwinOut,
)
from app.services import digital_twin_service


router = APIRouter(prefix="/digital-twin", tags=["Module 13 - Equipment Digital Twin"])


@router.get("/{equipment_id}", response_model=EquipmentDigitalTwinOut)
def get_equipment_digital_twin(
    equipment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return digital_twin_service.get_or_initialize_twin(db, equipment_id, user_id=current_user.id)


@router.put("/{equipment_id}", response_model=EquipmentDigitalTwinOut)
def update_equipment_digital_twin(
    equipment_id: int,
    payload: DigitalTwinUpdateRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return digital_twin_service.update_digital_twin(db, equipment_id, payload, current_user.id)


@router.post("/{equipment_id}/sync", response_model=EquipmentDigitalTwinOut)
def sync_equipment_digital_twin(
    equipment_id: int,
    payload: DigitalTwinSyncRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return digital_twin_service.sync_digital_twin(db, equipment_id, payload, current_user.id)
