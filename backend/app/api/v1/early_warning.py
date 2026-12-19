from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.early_warning import EarlyWarningAlert, EarlyWarningConfig
from app.models.equipment import Equipment
from app.schemas.early_warning import (
    EarlyWarningAlertOut,
    EarlyWarningConfigOut,
    EarlyWarningConfigUpdate,
    EvaluateEarlyWarningRequest,
)
from app.services import early_warning_service


router = APIRouter(prefix="/early-warnings", tags=["Early Warning & Risk Escalation"])


@router.get("/configs", response_model=list[EarlyWarningConfigOut])
def list_warning_configs(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    early_warning_service.ensure_default_early_warning_config(db)
    return db.scalars(select(EarlyWarningConfig)).all()


@router.put("/configs", response_model=EarlyWarningConfigOut)
def update_warning_config(
    payload: EarlyWarningConfigUpdate,
    current_user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return early_warning_service.upsert_early_warning_config(db, payload, current_user.id)


@router.post("/evaluate", response_model=EarlyWarningAlertOut, status_code=status.HTTP_201_CREATED)
def evaluate_equipment_warnings(
    payload: EvaluateEarlyWarningRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return early_warning_service.evaluate_early_warning(db, payload, current_user.id)


@router.get("/alerts", response_model=list[EarlyWarningAlertOut])
def list_alerts(
    equipment_id: Optional[int] = Query(default=None),
    warning_level: Optional[str] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(EarlyWarningAlert).order_by(EarlyWarningAlert.created_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(EarlyWarningAlert.equipment_id == equipment_id)
    if warning_level:
        stmt = stmt.where(EarlyWarningAlert.warning_level == warning_level)
    alerts = list(db.scalars(stmt).all())
    eq_map = {e.id: e for e in db.scalars(select(Equipment)).all()}
    return [early_warning_service._to_out(a, eq_map.get(a.equipment_id)) for a in alerts]


@router.post("/alerts/{alert_id}/acknowledge", response_model=EarlyWarningAlertOut)
def acknowledge_alert(
    alert_id: int,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return early_warning_service.acknowledge_alert(db, alert_id, current_user.id)
