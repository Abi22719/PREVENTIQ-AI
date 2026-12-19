from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.equipment import Equipment
from app.models.investigation_agent import FailureInvestigationReport
from app.schemas.investigation_agent import (
    FailureInvestigationReportOut,
    RunInvestigationAgentRequest,
)
from app.services import investigation_agent_service


router = APIRouter(prefix="/investigation-agent", tags=["AI Failure Investigation Agent"])


@router.post("/investigate", response_model=FailureInvestigationReportOut, status_code=status.HTTP_201_CREATED)
def trigger_ai_investigation(
    payload: RunInvestigationAgentRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return investigation_agent_service.run_investigation_agent(db, payload, current_user.id)


@router.get("/reports", response_model=list[FailureInvestigationReportOut])
def list_investigation_reports(
    equipment_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(FailureInvestigationReport).order_by(FailureInvestigationReport.created_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(FailureInvestigationReport.equipment_id == equipment_id)
    reports = list(db.scalars(stmt).all())
    eq_cache = {e.id: e for e in db.scalars(select(Equipment)).all()}
    return [investigation_agent_service._to_out(r, eq_cache.get(r.equipment_id)) for r in reports]


@router.get("/reports/{report_id}", response_model=FailureInvestigationReportOut)
def get_investigation_report(
    report_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rep = db.get(FailureInvestigationReport, report_id)
    if not rep:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigation report not found.")
    eq = db.get(Equipment, rep.equipment_id)
    return investigation_agent_service._to_out(rep, eq)
