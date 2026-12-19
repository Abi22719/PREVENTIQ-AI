from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.schemas.edge import (
    EdgeBufferReadingCreate,
    EdgeConnectivityUpdate,
    EdgeGatewayOut,
    EdgeSyncLogOut,
    OfflineSensorBufferOut,
)
from app.services import edge_service


router = APIRouter(prefix="/edge", tags=["Edge & Offline Intelligence"])


@router.get("/gateways", response_model=list[EdgeGatewayOut])
def list_gateways(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return edge_service.list_gateways(db)


@router.put("/gateways/{gateway_id}/connectivity", response_model=EdgeGatewayOut)
def update_gateway_connectivity(
    gateway_id: int,
    payload: EdgeConnectivityUpdate,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return edge_service.update_connectivity(db, gateway_id, payload, current_user.id)


@router.post("/buffer", response_model=OfflineSensorBufferOut, status_code=status.HTTP_201_CREATED)
def buffer_sensor_reading(
    payload: EdgeBufferReadingCreate,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return edge_service.buffer_reading(db, payload, current_user.id)


@router.get("/buffer", response_model=list[OfflineSensorBufferOut])
def list_buffer_records(
    gateway_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return edge_service.list_buffer_records(db, gateway_id)


@router.post("/gateways/{gateway_id}/sync", response_model=EdgeSyncLogOut)
def sync_gateway(
    gateway_id: int,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return edge_service.sync_gateway(db, gateway_id, current_user.id)


@router.get("/sync-logs", response_model=list[EdgeSyncLogOut])
def list_sync_logs(
    gateway_id: Optional[int] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return edge_service.list_sync_logs(db, gateway_id)
