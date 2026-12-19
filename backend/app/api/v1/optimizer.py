from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.optimizer import MaintenanceOptimizationRun
from app.schemas.optimizer import (
    ApproveOptimizationRequest,
    MaintenanceOptimizationRunOut,
    RunOptimizationRequest,
)
from app.services import optimizer_service


router = APIRouter(prefix="/optimizer", tags=["Module 16 - Multi-Objective Maintenance Optimizer"])


@router.post("/run", response_model=MaintenanceOptimizationRunOut, status_code=status.HTTP_201_CREATED)
def run_optimization(
    payload: RunOptimizationRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return optimizer_service.run_multi_objective_optimization(db, payload, current_user.id)


@router.post("/runs/{run_id}/approve", response_model=MaintenanceOptimizationRunOut)
def approve_or_reject_plan(
    run_id: int,
    payload: ApproveOptimizationRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return optimizer_service.approve_optimization_run(db, run_id, payload, current_user.id)


@router.get("/runs", response_model=list[MaintenanceOptimizationRunOut])
def list_optimization_runs(
    equipment_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(MaintenanceOptimizationRun).order_by(MaintenanceOptimizationRun.created_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(MaintenanceOptimizationRun.equipment_id == equipment_id)
    runs = list(db.scalars(stmt).all())
    return [optimizer_service.get_optimization_run_or_404(db, r.id) for r in runs]


@router.get("/runs/{run_id}", response_model=MaintenanceOptimizationRunOut)
def get_optimization_run(
    run_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return optimizer_service.get_optimization_run_or_404(db, run_id)
