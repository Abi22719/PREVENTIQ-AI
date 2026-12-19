from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.explainability import ExplainabilityReport
from app.schemas.explainability import (
    ExplainabilityReportOut,
    GenerateExplainabilityRequest,
)
from app.services import explainability_service


router = APIRouter(prefix="/explainability", tags=["Module 09 - Model Explainability & Reliability"])


@router.post("/generate", response_model=ExplainabilityReportOut, status_code=status.HTTP_201_CREATED)
def generate_report(
    payload: GenerateExplainabilityRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return explainability_service.generate_explainability_report(db, payload, current_user.id)


@router.get("/reports", response_model=list[ExplainabilityReportOut])
def list_reports(
    equipment_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(ExplainabilityReport).order_by(ExplainabilityReport.created_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(ExplainabilityReport.equipment_id == equipment_id)
    return db.scalars(stmt).all()


@router.get("/reports/{report_id}", response_model=ExplainabilityReportOut)
def get_report(
    report_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = db.get(ExplainabilityReport, report_id)
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Explainability report not found.")
    return report
