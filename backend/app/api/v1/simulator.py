from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.simulator import CounterfactualScenarioRun
from app.schemas.simulator import (
    CompareScenariosRequest,
    CounterfactualScenarioRunOut,
    RunCounterfactualRequest,
)
from app.services import simulator_service


router = APIRouter(prefix="/simulator", tags=["Module 14 - Counterfactual & Consequence Simulator"])


@router.post("/run", response_model=CounterfactualScenarioRunOut, status_code=status.HTTP_201_CREATED)
def run_scenario(
    payload: RunCounterfactualRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return simulator_service.run_counterfactual_scenario(db, payload, current_user.id)


@router.post("/compare", response_model=list[CounterfactualScenarioRunOut], status_code=status.HTTP_201_CREATED)
def compare_multiple_scenarios(
    payload: CompareScenariosRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return simulator_service.compare_scenarios(db, payload, current_user.id)


@router.get("/scenarios", response_model=list[CounterfactualScenarioRunOut])
def list_saved_scenarios(
    equipment_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(CounterfactualScenarioRun).order_by(CounterfactualScenarioRun.created_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(CounterfactualScenarioRun.equipment_id == equipment_id)
    return db.scalars(stmt).all()


@router.get("/scenarios/{scenario_id}", response_model=CounterfactualScenarioRunOut)
def get_scenario(
    scenario_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sc = db.get(CounterfactualScenarioRun, scenario_id)
    if not sc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scenario run not found.")
    return sc
