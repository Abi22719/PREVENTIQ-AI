from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.classification import FaultInvestigationCase
from app.schemas.classification import (
    FaultInvestigationCaseOut,
    RunOpenSetClassificationRequest,
    TechnicianConfirmFaultRequest,
)
from app.services import classification_service


router = APIRouter(
    prefix="/classification",
    tags=["Module 07 - Fault Classification & Open-Set Investigation"],
)


@router.post("/investigate", response_model=list[FaultInvestigationCaseOut], status_code=status.HTTP_201_CREATED)
def run_open_set_investigation(
    payload: RunOpenSetClassificationRequest,
    _user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return classification_service.run_open_set_classification(db, payload)


@router.get("/cases", response_model=list[FaultInvestigationCaseOut])
def list_investigation_cases(
    equipment_id: Optional[int] = Query(default=None),
    unknown_only: bool = Query(default=False),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(FaultInvestigationCase).order_by(FaultInvestigationCase.created_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(FaultInvestigationCase.equipment_id == equipment_id)
    if unknown_only:
        stmt = stmt.where(FaultInvestigationCase.is_open_set_unknown.is_(True))
    if status_filter:
        stmt = stmt.where(FaultInvestigationCase.investigation_status == status_filter)
    return db.scalars(stmt).all()


@router.get("/unknown-cases", response_model=list[FaultInvestigationCaseOut])
def list_unknown_pattern_cases(
    equipment_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(FaultInvestigationCase)
        .where(FaultInvestigationCase.is_open_set_unknown.is_(True))
        .order_by(FaultInvestigationCase.created_at.desc())
    )
    if equipment_id is not None:
        stmt = stmt.where(FaultInvestigationCase.equipment_id == equipment_id)
    return db.scalars(stmt).all()


@router.get("/cases/{case_id}", response_model=FaultInvestigationCaseOut)
def get_investigation_case(
    case_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = db.get(FaultInvestigationCase, case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    return case


@router.post("/cases/{case_id}/confirm", response_model=FaultInvestigationCaseOut)
def confirm_fault_after_inspection(
    case_id: int,
    payload: TechnicianConfirmFaultRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return classification_service.technician_confirm_case(db, case_id, payload, current_user.id)
