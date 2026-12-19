from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.ml.train_baseline import train_and_register_baseline_models
from app.models.auth import User
from app.models.fault_detection import FaultDetectionRun, MLModelRegistry
from app.schemas.fault_detection import (
    FaultDetectionRunOut,
    MLModelRegistryOut,
    ModelSelectionRecommendationOut,
    RunFaultDetectionRequest,
    TrainClassifierRequest,
    TrainIsolationForestRequest,
)
from app.services import fault_detection_service


router = APIRouter(prefix="/fault-detection", tags=["Module 06 - Multi-Model HVAC Fault Detection"])


@router.get("/models", response_model=list[MLModelRegistryOut])
def list_registered_models(
    task_type: Optional[str] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    train_and_register_baseline_models(db)
    stmt = select(MLModelRegistry).order_by(MLModelRegistry.trained_at.desc())
    if task_type:
        stmt = stmt.where(MLModelRegistry.task_type == task_type)
    return db.scalars(stmt).all()


@router.get("/recommend/{equipment_id}", response_model=ModelSelectionRecommendationOut)
def recommend_models(
    equipment_id: int,
    upload_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return fault_detection_service.recommend_models_for_equipment(db, equipment_id, upload_id=upload_id)


@router.post("/models/train-isolation-forest", response_model=MLModelRegistryOut, status_code=status.HTTP_201_CREATED)
def train_isolation_forest(
    payload: TrainIsolationForestRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return fault_detection_service.train_custom_isolation_forest(db, payload, current_user.id)


@router.post("/models/train-classifier", response_model=MLModelRegistryOut, status_code=status.HTTP_201_CREATED)
def train_classifier(
    payload: TrainClassifierRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return fault_detection_service.train_custom_classifier(db, payload, current_user.id)


@router.post("/run", response_model=FaultDetectionRunOut, status_code=status.HTTP_201_CREATED)
def execute_fault_detection(
    payload: RunFaultDetectionRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return fault_detection_service.run_fault_detection(db, payload, current_user.id)


@router.get("/runs", response_model=list[FaultDetectionRunOut])
def list_detection_runs(
    equipment_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(FaultDetectionRun).order_by(FaultDetectionRun.created_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(FaultDetectionRun.equipment_id == equipment_id)
    runs = list(db.scalars(stmt).all())
    return [fault_detection_service.get_detection_run_or_404(db, r.id) for r in runs]


@router.get("/runs/{run_id}", response_model=FaultDetectionRunOut)
def get_detection_run(
    run_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return fault_detection_service.get_detection_run_or_404(db, run_id)
