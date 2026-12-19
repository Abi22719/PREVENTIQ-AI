from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.sensor_diagnostics import SensorDiagnosticAssessment
from app.schemas.sensor_diagnostics import (
    RunSensorDiagnosticsRequest,
    SensorDiagnosticAssessmentOut,
)
from app.services import sensor_diagnostics_service


router = APIRouter(
    prefix="/sensor-diagnostics",
    tags=["Sensor Failure vs Equipment Failure Intelligence"],
)


@router.post("/analyze", response_model=list[SensorDiagnosticAssessmentOut], status_code=status.HTTP_201_CREATED)
def analyze_sensor_vs_equipment(
    payload: RunSensorDiagnosticsRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return sensor_diagnostics_service.run_sensor_vs_equipment_diagnostics(db, payload, current_user.id)


@router.get("/assessments", response_model=list[SensorDiagnosticAssessmentOut])
def list_assessments(
    equipment_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(SensorDiagnosticAssessment).order_by(SensorDiagnosticAssessment.created_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(SensorDiagnosticAssessment.equipment_id == equipment_id)
    return db.scalars(stmt).all()
