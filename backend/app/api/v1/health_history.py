from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.auth import User
from app.schemas.health_history import EquipmentHealthHistoryOut
from app.services import health_history_service


router = APIRouter(prefix="/health-history", tags=["Equipment Health History & Failure Memory"])


@router.get("/{equipment_id}", response_model=EquipmentHealthHistoryOut)
def get_equipment_health_history(
    equipment_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return health_history_service.retrieve_relevant_history(db, equipment_id)
