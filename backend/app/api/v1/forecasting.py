from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.forecasting import SensorForecastRun
from app.schemas.forecasting import GenerateForecastRequest, SensorForecastRunOut
from app.services import forecasting_service


router = APIRouter(prefix="/forecasting", tags=["Module 08 - Failure Forecasting & Uncertainty Engine"])


@router.post("/run", response_model=SensorForecastRunOut, status_code=status.HTTP_201_CREATED)
def run_forecast(
    payload: GenerateForecastRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return forecasting_service.generate_sensor_forecast(db, payload, current_user.id)


@router.get("/runs", response_model=list[SensorForecastRunOut])
def list_forecasts(
    equipment_id: Optional[int] = Query(default=None),
    target_sensor: Optional[str] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(SensorForecastRun).order_by(SensorForecastRun.created_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(SensorForecastRun.equipment_id == equipment_id)
    if target_sensor:
        stmt = stmt.where(SensorForecastRun.target_sensor == target_sensor)
    return db.scalars(stmt).all()


@router.get("/runs/{forecast_id}", response_model=SensorForecastRunOut)
def get_forecast(
    forecast_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = db.get(SensorForecastRun, forecast_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Forecast run not found.")
    return run
