from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.preprocessing import (
    EquipmentFeatureSummary,
    PreprocessingPipeline,
    PreprocessingRun,
)
from app.schemas.preprocessing import (
    EquipmentFeatureSummaryOut,
    ExecutePreprocessingRequest,
    FeaturePreviewResponse,
    PreprocessingPipelineCreate,
    PreprocessingPipelineOut,
    PreprocessingRunOut,
)
from app.services import preprocessing_service


router = APIRouter(prefix="/preprocessing", tags=["Module 05 - AI Preprocessing & Feature Engineering"])


@router.get("/pipelines", response_model=list[PreprocessingPipelineOut])
def list_pipelines(
    equipment_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(PreprocessingPipeline).order_by(PreprocessingPipeline.updated_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(
            (PreprocessingPipeline.equipment_id == equipment_id)
            | (PreprocessingPipeline.equipment_id.is_(None))
        )
    return db.scalars(stmt).all()


@router.post("/pipelines", response_model=PreprocessingPipelineOut, status_code=status.HTTP_201_CREATED)
def create_pipeline(
    payload: PreprocessingPipelineCreate,
    current_user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return preprocessing_service.create_pipeline(db, payload, current_user.id)


@router.post("/run", response_model=PreprocessingRunOut, status_code=status.HTTP_201_CREATED)
def run_pipeline(
    payload: ExecutePreprocessingRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return preprocessing_service.run_preprocessing_pipeline(db, payload, current_user.id)


@router.get("/runs", response_model=list[PreprocessingRunOut])
def list_runs(
    equipment_id: Optional[int] = Query(default=None),
    pipeline_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(PreprocessingRun).order_by(PreprocessingRun.created_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(PreprocessingRun.equipment_id == equipment_id)
    if pipeline_id is not None:
        stmt = stmt.where(PreprocessingRun.pipeline_id == pipeline_id)
    return db.scalars(stmt).all()


@router.get("/runs/{run_id}/preview", response_model=FeaturePreviewResponse)
def preview_run_output(
    run_id: int,
    limit: int = Query(default=30, ge=1, le=200),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return preprocessing_service.preview_run_features(db, run_id, limit=limit)


@router.get("/equipment/{equipment_id}/summary", response_model=EquipmentFeatureSummaryOut)
def get_equipment_feature_summary(
    equipment_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    summary = db.scalar(
        select(EquipmentFeatureSummary).where(EquipmentFeatureSummary.equipment_id == equipment_id)
    )
    if not summary:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No feature engineering summary available for this equipment yet.",
        )
    return summary
