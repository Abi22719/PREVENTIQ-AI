from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.learning import MaintenanceOutcomeFeedback, ModelRetrainingRun
from app.schemas.learning import (
    AdminModelDecisionRequest,
    ContinuousLearningDashboardOut,
    CreateOutcomeFeedbackRequest,
    MaintenanceOutcomeFeedbackOut,
    ModelRetrainingRunOut,
    TriggerRetrainingRequest,
    VerifyFeedbackGroundTruthRequest,
)
from app.services import learning_service


router = APIRouter(prefix="/learning", tags=["Module 18 - Outcome Verification & Continuous Learning"])


@router.post("/feedback", response_model=MaintenanceOutcomeFeedbackOut, status_code=status.HTTP_201_CREATED)
def submit_outcome_feedback(
    payload: CreateOutcomeFeedbackRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return learning_service.record_outcome_feedback(db, payload, current_user.id)


@router.post("/feedback/{feedback_id}/verify", response_model=MaintenanceOutcomeFeedbackOut)
def verify_feedback_ground_truth(
    feedback_id: int,
    payload: VerifyFeedbackGroundTruthRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return learning_service.verify_feedback_as_ground_truth(db, feedback_id, payload, current_user.id)


@router.get("/feedback", response_model=list[MaintenanceOutcomeFeedbackOut])
def list_feedback(
    equipment_id: Optional[int] = Query(default=None),
    verified_only: bool = Query(default=False),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(MaintenanceOutcomeFeedback).order_by(MaintenanceOutcomeFeedback.created_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(MaintenanceOutcomeFeedback.equipment_id == equipment_id)
    if verified_only:
        stmt = stmt.where(MaintenanceOutcomeFeedback.is_ground_truth_verified.is_(True))
    return db.scalars(stmt).all()


@router.get("/dashboard", response_model=ContinuousLearningDashboardOut)
def get_continuous_learning_dashboard(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return learning_service.compute_learning_dashboard(db)


@router.post("/retrain", response_model=ModelRetrainingRunOut, status_code=status.HTTP_201_CREATED)
def trigger_retraining(
    payload: TriggerRetrainingRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return learning_service.trigger_controlled_retraining(db, payload, current_user.id)


@router.get("/retrain", response_model=list[ModelRetrainingRunOut])
def list_retraining_runs(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.scalars(select(ModelRetrainingRun).order_by(ModelRetrainingRun.created_at.desc())).all()


@router.post("/retrain/{retrain_run_id}/decision", response_model=ModelRetrainingRunOut)
def admin_approve_or_reject_model(
    retrain_run_id: int,
    payload: AdminModelDecisionRequest,
    admin_user: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
):
    return learning_service.admin_decide_retrained_model(db, retrain_run_id, payload, admin_user.id)


@router.post("/retrain/{retrain_run_id}/rollback", response_model=ModelRetrainingRunOut)
def admin_rollback_model(
    retrain_run_id: int,
    notes: str = Query(default=""),
    admin_user: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
):
    return learning_service.admin_rollback_model(db, retrain_run_id, admin_user.id, notes=notes)
