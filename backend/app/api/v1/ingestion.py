from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.ingestion import SensorUpload
from app.schemas.ingestion import (
    IngestionPreviewResponse,
    SensorReadingsPage,
    SensorUploadOut,
)
from app.services import ingestion_service


router = APIRouter(prefix="/ingestion", tags=["Module 03 - Intelligent Sensor Data Ingestion"])


@router.post("/preview", response_model=IngestionPreviewResponse)
async def preview_sensor_dataset(
    equipment_id: int = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return await ingestion_service.preview_upload(db, equipment_id, file, current_user.id)


@router.post("/import/{upload_id}", response_model=SensorUploadOut)
def confirm_import_upload(
    upload_id: int,
    _user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return ingestion_service.confirm_import_from_preview(db, upload_id)


@router.post("/upload", response_model=SensorUploadOut, status_code=status.HTTP_201_CREATED)
async def upload_and_import_dataset(
    equipment_id: int = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return await ingestion_service.direct_import_upload(db, equipment_id, file, current_user.id)


@router.get("/uploads", response_model=list[SensorUploadOut])
def list_sensor_uploads(
    equipment_id: Optional[int] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return ingestion_service.list_uploads(db, equipment_id=equipment_id, status_filter=status_filter)


@router.get("/uploads/{upload_id}", response_model=SensorUploadOut)
def get_sensor_upload(
    upload_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    upload = db.get(SensorUpload, upload_id)
    if not upload:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sensor upload not found.")
    return upload


@router.get("/uploads/{upload_id}/records", response_model=SensorReadingsPage)
def get_upload_records(
    upload_id: int,
    valid_only: Optional[bool] = Query(default=None),
    sensor_name: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return ingestion_service.get_upload_readings(
        db=db,
        upload_id=upload_id,
        valid_only=valid_only,
        sensor_name=sensor_name,
        page=page,
        page_size=page_size,
    )
