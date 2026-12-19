import hashlib
import json
import uuid
from datetime import datetime, timezone
from fastapi import HTTPException, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.models.edge import EdgeGateway, EdgeSyncLog, OfflineSensorBuffer
from app.models.equipment import Equipment
from app.models.ingestion import SensorReading, SensorUpload
from app.schemas.edge import (
    EdgeBufferReadingCreate,
    EdgeConnectivityUpdate,
    EdgeGatewayOut,
)
from app.services import governance_service


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_default_edge_gateway(db: Session) -> None:
    existing = db.scalar(select(EdgeGateway).limit(1))
    if existing:
        return
    first_eq = db.scalar(select(Equipment).order_by(Equipment.id).limit(1))
    db.add(
        EdgeGateway(
            gateway_code="EDGE-GW-01",
            name="Plant Room Edge Gateway 01",
            equipment_id=first_eq.id if first_eq else None,
            connectivity_status="online",
            internet_connected=True,
            last_heartbeat_at=utcnow(),
            last_successful_sync_at=utcnow(),
            local_equipment_status="nominal_local",
        )
    )
    db.commit()


def _gateway_to_out(db: Session, gw: EdgeGateway) -> EdgeGatewayOut:
    buffered_count = (
        db.scalar(
            select(func.count(OfflineSensorBuffer.id)).where(OfflineSensorBuffer.gateway_id == gw.id)
        )
        or 0
    )
    pending_count = (
        db.scalar(
            select(func.count(OfflineSensorBuffer.id)).where(
                OfflineSensorBuffer.gateway_id == gw.id,
                OfflineSensorBuffer.sync_status == "buffered",
            )
        )
        or 0
    )
    local_alerts_count = (
        db.scalar(
            select(func.count(OfflineSensorBuffer.id)).where(
                OfflineSensorBuffer.gateway_id == gw.id,
                OfflineSensorBuffer.local_anomaly_flag.is_(True),
            )
        )
        or 0
    )
    return EdgeGatewayOut(
        id=gw.id,
        gateway_code=gw.gateway_code,
        name=gw.name,
        equipment_id=gw.equipment_id,
        connectivity_status=gw.connectivity_status,
        internet_connected=gw.internet_connected,
        last_heartbeat_at=gw.last_heartbeat_at,
        last_successful_sync_at=gw.last_successful_sync_at,
        local_equipment_status=gw.local_equipment_status,
        sync_error_message=gw.sync_error_message,
        buffered_count=buffered_count,
        pending_sync_count=pending_count,
        local_alerts_count=local_alerts_count,
        created_at=gw.created_at,
    )


def list_gateways(db: Session) -> list[EdgeGatewayOut]:
    ensure_default_edge_gateway(db)
    gws = list(db.scalars(select(EdgeGateway).order_by(EdgeGateway.id)).all())
    return [_gateway_to_out(db, gw) for gw in gws]


def update_connectivity(
    db: Session, gateway_id: int, payload: EdgeConnectivityUpdate, user_id: int
) -> EdgeGatewayOut:
    gw = db.get(EdgeGateway, gateway_id)
    if not gw:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Edge gateway not found.")
    gw.connectivity_status = payload.connectivity_status
    gw.internet_connected = payload.internet_connected
    gw.sync_error_message = payload.sync_error_message
    gw.last_heartbeat_at = utcnow()
    governance_service.record_audit_log(
        db,
        module="edge",
        action="edge_connectivity_changed",
        entity_type="edge_gateway",
        entity_id=str(gw.id),
        actor_user_id=user_id,
        details={
            "connectivity_status": payload.connectivity_status,
            "internet_connected": payload.internet_connected,
        },
        commit=False,
    )
    db.commit()
    db.refresh(gw)
    return _gateway_to_out(db, gw)


def _evaluate_local_threshold(sensor_type: str, value: float) -> tuple[bool, str | None]:
    """Lightweight local rule check runnable on an edge node without cloud ML models."""
    st = sensor_type.lower()
    if "temp" in st and (value < -5.0 or value > 45.0):
        return True, f"Local edge alert: {sensor_type} reading {value} outside [-5, 45] nominal local band."
    if "pressure" in st and (value < 0.0 or value > 600.0):
        return True, f"Local edge alert: {sensor_type} reading {value} outside [0, 600] Pa local limit."
    if "vibr" in st and value > 7.5:
        return True, f"Local edge alert: {sensor_type} reading {value} exceeded 7.5 local vibration limit."
    if "energy" in st and value > 120.0:
        return True, f"Local edge alert: {sensor_type} reading {value} exceeded 120 kW local ceiling."
    if "humid" in st and (value < 5.0 or value > 95.0):
        return True, f"Local edge alert: {sensor_type} reading {value}% outside [5%, 95%] local band."
    return False, None


def buffer_reading(db: Session, payload: EdgeBufferReadingCreate, user_id: int) -> OfflineSensorBuffer:
    gw = db.get(EdgeGateway, payload.gateway_id)
    if not gw:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Edge gateway not found.")
    eq = db.get(Equipment, payload.equipment_id)
    if not eq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    record_uuid = payload.client_record_uuid or str(uuid.uuid4())
    existing = db.scalar(
        select(OfflineSensorBuffer).where(OfflineSensorBuffer.client_record_uuid == record_uuid)
    )
    if existing:
        return existing

    ts = payload.timestamp or utcnow()
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)

    is_anom, alert_msg = _evaluate_local_threshold(payload.sensor_type, payload.numeric_value)
    buf = OfflineSensorBuffer(
        gateway_id=gw.id,
        equipment_id=eq.id,
        client_record_uuid=record_uuid,
        timestamp=ts,
        sensor_name=payload.sensor_name,
        sensor_type=payload.sensor_type,
        unit=payload.unit,
        numeric_value=payload.numeric_value,
        local_anomaly_flag=is_anom,
        local_alert_message=alert_msg,
        sync_status="buffered",
    )
    db.add(buf)
    gw.last_heartbeat_at = utcnow()
    if is_anom:
        gw.local_equipment_status = "attention_local"
    governance_service.record_audit_log(
        db,
        module="edge",
        action="edge_reading_buffered",
        entity_type="offline_sensor_buffer",
        entity_id=record_uuid,
        actor_user_id=user_id,
        details={"gateway_id": gw.id, "local_anomaly": is_anom, "connectivity": gw.connectivity_status},
        commit=False,
    )
    db.commit()
    db.refresh(buf)
    return buf


def sync_gateway(db: Session, gateway_id: int, user_id: int) -> EdgeSyncLog:
    gw = db.get(EdgeGateway, gateway_id)
    if not gw:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Edge gateway not found.")

    pending = list(
        db.scalars(
            select(OfflineSensorBuffer)
            .where(
                OfflineSensorBuffer.gateway_id == gw.id,
                OfflineSensorBuffer.sync_status == "buffered",
            )
            .order_by(OfflineSensorBuffer.timestamp.asc())
        ).all()
    )

    if not gw.internet_connected or gw.connectivity_status == "offline":
        msg = "Cannot synchronize while gateway is offline or internet_connected is false."
        gw.sync_error_message = msg
        log = EdgeSyncLog(
            gateway_id=gw.id,
            records_attempted=len(pending),
            records_synced=0,
            duplicates_skipped=0,
            conflicts_detected=0,
            status="failed_offline",
            error_detail=msg,
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=msg)

    if not pending:
        log = EdgeSyncLog(
            gateway_id=gw.id,
            records_attempted=0,
            records_synced=0,
            duplicates_skipped=0,
            conflicts_detected=0,
            status="no_pending_records",
        )
        db.add(log)
        gw.last_successful_sync_at = utcnow()
        gw.sync_error_message = None
        db.commit()
        db.refresh(log)
        return log

    now = utcnow()
    synced = 0
    dups = 0
    conflicts = 0

    # Group new insertions by equipment_id to attach valid SensorUpload parent audit rows
    uploads_by_eq: dict[int, SensorUpload] = {}

    for rec in pending:
        # Check existing SensorReading for same (equipment_id, timestamp, sensor_name)
        existing_cloud = db.scalar(
            select(SensorReading).where(
                SensorReading.equipment_id == rec.equipment_id,
                SensorReading.timestamp == rec.timestamp,
                SensorReading.sensor_name == rec.sensor_name,
            )
        )
        if existing_cloud is not None:
            if (
                existing_cloud.numeric_value is not None
                and abs(existing_cloud.numeric_value - rec.numeric_value) < 1e-6
            ):
                rec.sync_status = "duplicate_skipped"
                rec.conflict_note = f"Duplicate skipped: matches cloud SensorReading #{existing_cloud.id}."
                rec.synced_at = now
                dups += 1
            else:
                rec.sync_status = "conflict_resolved"
                rec.conflict_note = (
                    f"Conflict detected against cloud SensorReading #{existing_cloud.id} "
                    f"(cloud={existing_cloud.numeric_value}, edge={rec.numeric_value}); "
                    "cloud value preserved and edge record quarantined for review."
                )
                rec.synced_at = now
                conflicts += 1
            continue

        upload = uploads_by_eq.get(rec.equipment_id)
        if upload is None:
            batch_bytes = json.dumps({"gateway": gw.gateway_code, "synced_at": now.isoformat()}).encode()
            upload = SensorUpload(
                equipment_id=rec.equipment_id,
                uploaded_by=user_id,
                original_filename=f"edge_sync_{gw.gateway_code}_{now.strftime('%Y%m%d%H%M%S')}.json",
                stored_filepath=f"edge_sync://{gw.gateway_code}/{now.strftime('%Y%m%d%H%M%S')}",
                file_format="json",
                file_size_bytes=len(batch_bytes),
                file_hash_sha256=hashlib.sha256(batch_bytes).hexdigest(),
                status="imported",
                row_count_raw=0,
                row_count_valid=0,
                row_count_invalid=0,
                row_count_duplicates=0,
                missing_timestamps_count=0,
                detected_timestamp_column="timestamp",
                detected_schema={"source": "edge_gateway", "gateway_code": gw.gateway_code},
                validation_report={"source": "offline_buffer_sync"},
                imported_at=now,
            )
            db.add(upload)
            db.flush()
            uploads_by_eq[rec.equipment_id] = upload

        upload.row_count_raw += 1
        upload.row_count_valid += 1
        db.add(
            SensorReading(
                upload_id=upload.id,
                equipment_id=rec.equipment_id,
                row_index=upload.row_count_raw,
                timestamp=rec.timestamp,
                raw_timestamp=rec.timestamp.isoformat(),
                sensor_name=rec.sensor_name,
                sensor_type=rec.sensor_type,
                unit=rec.unit,
                raw_value=str(rec.numeric_value),
                numeric_value=rec.numeric_value,
                is_valid=True,
                is_duplicate=False,
            )
        )
        rec.sync_status = "synced"
        rec.synced_at = now
        synced += 1

    gw.last_successful_sync_at = now
    gw.last_heartbeat_at = now
    gw.sync_error_message = None

    log_status = "success" if conflicts == 0 else "completed_with_conflicts"
    log = EdgeSyncLog(
        gateway_id=gw.id,
        records_attempted=len(pending),
        records_synced=synced,
        duplicates_skipped=dups,
        conflicts_detected=conflicts,
        status=log_status,
        error_detail=f"{conflicts} timestamp conflict(s) flagged safely." if conflicts else None,
        synced_at=now,
    )
    db.add(log)
    governance_service.record_audit_log(
        db,
        module="edge",
        action="edge_buffer_synced",
        entity_type="edge_gateway",
        entity_id=str(gw.id),
        actor_user_id=user_id,
        details={"synced": synced, "duplicates_skipped": dups, "conflicts": conflicts},
        commit=False,
    )
    db.commit()
    db.refresh(log)
    return log


def list_buffer_records(db: Session, gateway_id: int | None = None) -> list[OfflineSensorBuffer]:
    stmt = select(OfflineSensorBuffer).order_by(desc(OfflineSensorBuffer.created_at))
    if gateway_id is not None:
        stmt = stmt.where(OfflineSensorBuffer.gateway_id == gateway_id)
    return list(db.scalars(stmt.limit(200)).all())


def list_sync_logs(db: Session, gateway_id: int | None = None) -> list[EdgeSyncLog]:
    stmt = select(EdgeSyncLog).order_by(desc(EdgeSyncLog.synced_at))
    if gateway_id is not None:
        stmt = stmt.where(EdgeSyncLog.gateway_id == gateway_id)
    return list(db.scalars(stmt.limit(50)).all())
