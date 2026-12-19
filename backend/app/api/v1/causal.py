from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.causal import CausalInvestigation
from app.schemas.causal import (
    CausalHypothesisOut,
    CausalInvestigationOut,
    CausalRuleCreateOrUpdate,
    CausalRuleOut,
    ReviewHypothesisRequest,
    RunCausalInvestigationRequest,
)
from app.services import causal_service


router = APIRouter(prefix="/causal", tags=["Module 10 - Causal Failure Investigation"])


@router.get("/rules", response_model=list[CausalRuleOut])
def list_engineering_rules(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return causal_service.ensure_default_causal_rules(db)


@router.put("/rules", response_model=CausalRuleOut)
def configure_engineering_rule(
    payload: CausalRuleCreateOrUpdate,
    current_user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return causal_service.upsert_causal_rule(db, payload, current_user.id)


@router.post("/investigate", response_model=CausalInvestigationOut, status_code=status.HTTP_201_CREATED)
def run_investigation(
    payload: RunCausalInvestigationRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return causal_service.run_causal_investigation(db, payload, current_user.id)


@router.get("/investigations", response_model=list[CausalInvestigationOut])
def list_investigations(
    equipment_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(CausalInvestigation).order_by(CausalInvestigation.created_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(CausalInvestigation.equipment_id == equipment_id)
    invs = list(db.scalars(stmt).all())
    return [causal_service.get_investigation_or_404(db, inv.id) for inv in invs]


@router.get("/investigations/{investigation_id}", response_model=CausalInvestigationOut)
def get_investigation(
    investigation_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return causal_service.get_investigation_or_404(db, investigation_id)


@router.post("/hypotheses/{hypothesis_id}/review", response_model=CausalHypothesisOut)
def review_causal_hypothesis(
    hypothesis_id: int,
    payload: ReviewHypothesisRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return causal_service.review_hypothesis(db, hypothesis_id, payload, current_user.id)
