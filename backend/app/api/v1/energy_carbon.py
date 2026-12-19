from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.energy_carbon import EnergyCarbonRecord
from app.schemas.energy_carbon import (
    AnalyzeEnergyCarbonRequest,
    CarbonConfigOut,
    CarbonConfigUpdate,
    EnergyCarbonRecordOut,
    EquipmentEnergyComparisonItem,
)
from app.services import energy_carbon_service


router = APIRouter(prefix="/energy-carbon", tags=["Energy & Carbon Intelligence"])


@router.get("/configs", response_model=list[CarbonConfigOut])
def list_emission_configs(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return energy_carbon_service.ensure_default_carbon_configs(db)


@router.put("/configs", response_model=CarbonConfigOut)
def configure_emission_factor(
    payload: CarbonConfigUpdate,
    current_user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return energy_carbon_service.upsert_carbon_config(db, payload, current_user.id)


@router.post("/analyze", response_model=EnergyCarbonRecordOut, status_code=status.HTTP_201_CREATED)
def analyze_energy_carbon(
    payload: AnalyzeEnergyCarbonRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return energy_carbon_service.analyze_energy_and_carbon(db, payload, current_user.id)


@router.get("/records", response_model=list[EnergyCarbonRecordOut])
def list_energy_records(
    equipment_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(EnergyCarbonRecord).order_by(EnergyCarbonRecord.created_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(EnergyCarbonRecord.equipment_id == equipment_id)
    return db.scalars(stmt).all()


@router.get("/equipment-comparison", response_model=list[EquipmentEnergyComparisonItem])
def equipment_energy_comparison(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return energy_carbon_service.get_equipment_comparison(db)
