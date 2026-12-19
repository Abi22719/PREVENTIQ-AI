from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.calibration import (
    CalibrationParameterVersion,
    SimulationValidationReport,
)
from app.schemas.calibration import (
    CalibrateSimulationRequest,
    CalibrationParameterVersionOut,
    SimulationValidationReportOut,
    ValidateSimulationRequest,
)
from app.services import calibration_service


router = APIRouter(prefix="/calibration", tags=["Module 15 - Simulation Calibration & Validation"])


@router.post("/calibrate", response_model=CalibrationParameterVersionOut, status_code=status.HTTP_201_CREATED)
def calibrate_simulation(
    payload: CalibrateSimulationRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return calibration_service.calibrate_simulator(db, payload, current_user.id)


@router.get("/versions", response_model=list[CalibrationParameterVersionOut])
def list_calibration_versions(
    equipment_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(CalibrationParameterVersion).order_by(CalibrationParameterVersion.created_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(CalibrationParameterVersion.equipment_id == equipment_id)
    return db.scalars(stmt).all()


@router.post("/validate", response_model=SimulationValidationReportOut, status_code=status.HTTP_201_CREATED)
def validate_simulation(
    payload: ValidateSimulationRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return calibration_service.validate_simulator(db, payload, current_user.id)


@router.get("/reports", response_model=list[SimulationValidationReportOut])
def list_validation_reports(
    equipment_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(SimulationValidationReport).order_by(SimulationValidationReport.created_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(SimulationValidationReport.equipment_id == equipment_id)
    return db.scalars(stmt).all()


@router.get("/reports/{report_id}", response_model=SimulationValidationReportOut)
def get_validation_report(
    report_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rep = db.get(SimulationValidationReport, report_id)
    if not rep:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Validation report not found.")
    return rep
