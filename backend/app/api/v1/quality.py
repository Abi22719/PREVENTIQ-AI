from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.quality import CleanedSensorReading, QualityReport, QualityThreshold
from app.schemas.quality import (
    CleanedReadingOut,
    PredictiveQualityContextOut,
    QualityReportOut,
    QualityThresholdCreateOrUpdate,
    QualityThresholdOut,
)
from app.services import quality_service


router = APIRouter(prefix="/quality", tags=["Module 04 - Sensor Trust & Data Quality Engine"])


@router.get("/thresholds", response_model=list[QualityThresholdOut])
def list_quality_thresholds(
    equipment_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    quality_service.ensure_default_thresholds(db)
    stmt = select(QualityThreshold).order_by(QualityThreshold.sensor_type)
    if equipment_id is not None:
        stmt = stmt.where(
            (QualityThreshold.equipment_id == equipment_id) | (QualityThreshold.equipment_id.is_(None))
        )
    else:
        stmt = stmt.where(QualityThreshold.equipment_id.is_(None))
    return db.scalars(stmt).all()


@router.put("/thresholds", response_model=QualityThresholdOut)
def configure_quality_threshold(
    payload: QualityThresholdCreateOrUpdate,
    current_user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return quality_service.upsert_threshold(db, payload, current_user.id)


@router.post("/analyze/{upload_id}", response_model=QualityReportOut, status_code=status.HTTP_201_CREATED)
def analyze_upload_quality(
    upload_id: int,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return quality_service.run_quality_analysis(db, upload_id, current_user.id)


@router.get("/reports", response_model=list[QualityReportOut])
def list_quality_reports(
    equipment_id: Optional[int] = Query(default=None),
    upload_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(QualityReport).order_by(QualityReport.analyzed_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(QualityReport.equipment_id == equipment_id)
    if upload_id is not None:
        stmt = stmt.where(QualityReport.upload_id == upload_id)
    reports = list(db.scalars(stmt).all())
    return [quality_service.get_quality_report_or_404(db, r.id) for r in reports]


@router.get("/reports/{report_id}", response_model=QualityReportOut)
def get_quality_report(
    report_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return quality_service.get_quality_report_or_404(db, report_id)


@router.get("/reports/{report_id}/cleaned", response_model=list[CleanedReadingOut])
def get_cleaned_series(
    report_id: int,
    sensor_name: Optional[str] = Query(default=None),
    limit: int = Query(default=500, ge=1, le=5000),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    quality_service.get_quality_report_or_404(db, report_id)
    stmt = (
        select(CleanedSensorReading)
        .where(CleanedSensorReading.report_id == report_id)
        .order_by(CleanedSensorReading.timestamp.asc())
        .limit(limit)
    )
    if sensor_name:
        stmt = stmt.where(CleanedSensorReading.sensor_name == sensor_name)
    return db.scalars(stmt).all()


@router.get("/predictive-context/{equipment_id}", response_model=PredictiveQualityContextOut)
def get_predictive_engine_context(
    equipment_id: int,
    min_score: float = Query(default=60.0, ge=0.0, le=100.0),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return quality_service.get_predictive_quality_context(db, equipment_id, min_score=min_score)
