from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.bayesian import BayesianDiagnosisSession, BayesianNetworkConfig
from app.schemas.bayesian import (
    AddBayesianEvidenceRequest,
    BayesianDiagnosisSessionOut,
    BayesianNetworkConfigOut,
    StartBayesianSessionRequest,
    UpdateBayesianPriorsRequest,
)
from app.services import bayesian_service


router = APIRouter(prefix="/bayesian", tags=["Module 11 - Bayesian Multi-Hypothesis Diagnosis"])


@router.get("/networks", response_model=list[BayesianNetworkConfigOut])
def list_bayesian_networks(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    bayesian_service.ensure_default_bayesian_network(db)
    return db.scalars(select(BayesianNetworkConfig)).all()


@router.put("/networks/{network_id}/priors", response_model=BayesianNetworkConfigOut)
def update_priors(
    network_id: int,
    payload: UpdateBayesianPriorsRequest,
    _user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return bayesian_service.update_network_priors(db, network_id, payload)


@router.post("/sessions", response_model=BayesianDiagnosisSessionOut, status_code=status.HTTP_201_CREATED)
def create_diagnosis_session(
    payload: StartBayesianSessionRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return bayesian_service.start_bayesian_session(db, payload, current_user.id)


@router.post("/sessions/{session_id}/update", response_model=BayesianDiagnosisSessionOut)
def update_diagnosis_with_evidence(
    session_id: int,
    payload: AddBayesianEvidenceRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return bayesian_service.update_bayesian_session(db, session_id, payload, current_user.id)


@router.get("/sessions", response_model=list[BayesianDiagnosisSessionOut])
def list_sessions(
    equipment_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(BayesianDiagnosisSession).order_by(BayesianDiagnosisSession.updated_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(BayesianDiagnosisSession.equipment_id == equipment_id)
    sessions = list(db.scalars(stmt).all())
    return [bayesian_service.get_session_or_404(db, s.id) for s in sessions]


@router.get("/sessions/{session_id}", response_model=BayesianDiagnosisSessionOut)
def get_session(
    session_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return bayesian_service.get_session_or_404(db, session_id)
