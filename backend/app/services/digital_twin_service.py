from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.digital_twin import EquipmentDigitalTwin
from app.models.equipment import Equipment
from app.models.ingestion import SensorReading, SensorUpload
from app.models.quality import QualityReport
from app.schemas.digital_twin import DigitalTwinSyncRequest, DigitalTwinUpdateRequest


AHU_STANDARD_TEMPLATE = {
    "template_name": "AHU-Standard-Twin-v1",
    "operating_parameters": {
        "design_airflow_cfm": 20000.0,
        "design_supply_temp_c": 13.5,
        "design_static_pressure_pa": 315.0,
        "rated_fan_speed_rpm": 1200.0,
        "rated_power_kw": 15.5,
    },
    "component_relationships": [
        {"from": "outside_air_damper", "to": "filter_bank", "relation": "air_intake_flow"},
        {"from": "filter_bank", "to": "cooling_coil", "relation": "filtered_air_stream"},
        {"from": "chw_valve", "to": "cooling_coil", "relation": "chilled_water_modulation"},
        {"from": "cooling_coil", "to": "supply_fan", "relation": "conditioned_air_stream"},
        {"from": "supply_fan", "to": "supply_duct", "relation": "pressurized_supply_airflow"},
    ],
}

SOFTWARE_TWIN_DISCLAIMER = (
    "This Digital Twin is a software representation combining latest telemetry, engineering estimates, "
    "and simplified steady-state equations. It is NOT a validated physical replica."
)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def get_or_initialize_twin(
    db: Session,
    equipment_id: int,
    user_id: Optional[int] = None,
) -> EquipmentDigitalTwin:
    eq = db.scalar(
        select(Equipment)
        .options(joinedload(Equipment.components))
        .where(Equipment.id == equipment_id)
    )
    if not eq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    twin = db.scalar(select(EquipmentDigitalTwin).where(EquipmentDigitalTwin.equipment_id == equipment_id))
    component_states = [
        {
            "component_id": c.id,
            "name": c.name,
            "component_type": c.component_type,
            "status": c.status,
            "manufacturer": c.manufacturer,
            "model": c.model,
            "notes": c.notes,
        }
        for c in eq.components
    ]

    if twin:
        # Keep component states refreshed from Module 02
        twin.component_states = component_states
        db.commit()
        db.refresh(twin)
        return twin

    specs = eq.specifications or {}
    op_params = dict(AHU_STANDARD_TEMPLATE["operating_parameters"])
    if "rated_airflow_cfm" in specs:
        op_params["design_airflow_cfm"] = specs["rated_airflow_cfm"]
    if "supply_fan_kw" in specs:
        op_params["rated_power_kw"] = specs["supply_fan_kw"]

    warnings = ["Twin has never been synchronized with sensor telemetry."]
    if not component_states:
        warnings.append("Twin is incomplete: no sub-components registered on this asset.")

    twin = EquipmentDigitalTwin(
        equipment_id=eq.id,
        template_name=AHU_STANDARD_TEMPLATE["template_name"] if eq.category == "AHU" else f"{eq.category}-Twin-v1",
        twin_version="1.0.0",
        operating_parameters=op_params,
        component_states=component_states,
        component_relationships=list(AHU_STANDARD_TEMPLATE["component_relationships"]),
        measured_values={},
        estimated_values={},
        simulated_values={},
        sync_status="incomplete" if not component_states else "never_synced",
        sync_warnings=warnings,
        software_twin_disclaimer=SOFTWARE_TWIN_DISCLAIMER,
        updated_by=user_id,
    )
    db.add(twin)
    db.commit()
    db.refresh(twin)
    return twin


def update_digital_twin(
    db: Session,
    equipment_id: int,
    payload: DigitalTwinUpdateRequest,
    user_id: int,
) -> EquipmentDigitalTwin:
    twin = get_or_initialize_twin(db, equipment_id, user_id=user_id)
    if payload.operating_parameters is not None:
        merged = dict(twin.operating_parameters)
        merged.update(payload.operating_parameters)
        twin.operating_parameters = merged
    if payload.component_relationships is not None:
        twin.component_relationships = payload.component_relationships
    if payload.template_name is not None:
        twin.template_name = payload.template_name
    twin.updated_by = user_id
    db.commit()
    db.refresh(twin)
    return twin


def sync_digital_twin(
    db: Session,
    equipment_id: int,
    payload: DigitalTwinSyncRequest,
    user_id: int,
) -> EquipmentDigitalTwin:
    twin = get_or_initialize_twin(db, equipment_id, user_id=user_id)

    upload = (
        db.get(SensorUpload, payload.upload_id)
        if payload.upload_id
        else db.scalar(
            select(SensorUpload)
            .where(
                SensorUpload.equipment_id == equipment_id,
                SensorUpload.status.in_(["imported", "imported_with_warnings"]),
            )
            .order_by(SensorUpload.created_at.desc())
            .limit(1)
        )
    )
    if not upload:
        twin.sync_status = "never_synced"
        twin.sync_warnings = ["No imported sensor dataset available to synchronize."]
        db.commit()
        db.refresh(twin)
        return twin

    valid_rows = list(
        db.scalars(
            select(SensorReading)
            .where(
                SensorReading.upload_id == upload.id,
                SensorReading.is_valid.is_(True),
                SensorReading.is_duplicate.is_(False),
                SensorReading.timestamp.is_not(None),
                SensorReading.numeric_value.is_not(None),
            )
            .order_by(SensorReading.timestamp.desc())
        ).all()
    )
    if not valid_rows:
        twin.sync_status = "incomplete"
        twin.sync_warnings = ["Selected upload contains zero valid timestamped sensor readings."]
        db.commit()
        db.refresh(twin)
        return twin

    latest_ts = _ensure_utc(valid_rows[0].timestamp)  # type: ignore[arg-type]

    # Collect latest measured reading per sensor_type & sensor_name
    measured_by_type: dict[str, float] = {}
    measured_details: dict[str, Any] = {}
    for r in valid_rows:
        if r.sensor_name not in measured_details:
            measured_details[r.sensor_name] = {
                "value": round(float(r.numeric_value), 3),  # type: ignore[arg-type]
                "unit": r.unit,
                "sensor_type": r.sensor_type,
                "timestamp": _ensure_utc(r.timestamp).isoformat(),  # type: ignore[arg-type]
            }
        if r.sensor_type not in measured_by_type:
            measured_by_type[r.sensor_type] = float(r.numeric_value)  # type: ignore[arg-type]

    # Estimated values (derived from telemetry + design specs)
    op = twin.operating_parameters
    design_flow = float(op.get("design_airflow_cfm", 20000.0))
    design_power = float(op.get("rated_power_kw", 15.5))
    meas_flow = measured_by_type.get("airflow")
    meas_press = measured_by_type.get("pressure")
    meas_power = measured_by_type.get("energy_consumption")

    airflow_ratio = round(meas_flow / design_flow, 3) if meas_flow and design_flow > 0 else None
    est_filter_loading_pct = (
        round(max(0.0, min(100.0, ((meas_press - 280.0) / 170.0) * 100.0)), 1)
        if meas_press is not None
        else None
    )
    est_specific_fan_power = (
        round((meas_power * 1000.0) / max(meas_flow, 1.0), 3)
        if meas_power is not None and meas_flow is not None
        else None
    )

    estimated_values = {
        "airflow_capacity_ratio": airflow_ratio,
        "estimated_filter_loading_pct": est_filter_loading_pct,
        "specific_fan_power_w_per_cfm": est_specific_fan_power,
    }

    # Simulated baseline values (from simplified affinity / steady-state model)
    meas_rpm = measured_by_type.get("fan_speed")
    rated_rpm = float(op.get("rated_fan_speed_rpm", 1200.0))
    rpm_ratio = (meas_rpm / rated_rpm) if (meas_rpm is not None and rated_rpm > 0) else 1.0
    sim_power_kw = round(design_power * (rpm_ratio ** 3), 3)
    sim_airflow_cfm = round(design_flow * rpm_ratio, 1)

    simulated_values = {
        "expected_fan_power_kw_affinity": sim_power_kw,
        "expected_airflow_cfm_affinity": sim_airflow_cfm,
        "expected_supply_temp_c": op.get("design_supply_temp_c", 13.5),
    }

    # Sync warnings (incomplete sensors, stale timestamp, low quality)
    warnings: list[str] = []
    expected_core = {"temperature", "pressure", "airflow", "energy_consumption"}
    missing_core = sorted(expected_core - set(measured_by_type.keys()))
    if missing_core:
        warnings.append(f"Incomplete sensor coverage: missing {', '.join(missing_core)}.")
    if not twin.component_states:
        warnings.append("No sub-components registered on asset.")

    age_hours = (datetime.now(timezone.utc) - latest_ts).total_seconds() / 3600.0
    if age_hours > payload.stale_after_hours:
        warnings.append(
            f"Latest synchronized sensor reading is {age_hours:.1f}h old (exceeds {payload.stale_after_hours}h threshold)."
        )

    latest_q = db.scalar(
        select(QualityReport)
        .where(QualityReport.upload_id == upload.id)
        .order_by(QualityReport.analyzed_at.desc())
        .limit(1)
    )
    if latest_q and latest_q.overall_score < 70.0:
        warnings.append(f"Synchronized dataset quality score is {latest_q.overall_score}/100 (below 70).")

    if missing_core or not twin.component_states:
        sync_status = "incomplete"
    elif age_hours > payload.stale_after_hours:
        sync_status = "stale_out_of_sync"
    else:
        sync_status = "synced"

    twin.measured_values = measured_details
    twin.estimated_values = estimated_values
    twin.simulated_values = simulated_values
    twin.sync_status = sync_status
    twin.sync_warnings = warnings
    twin.last_synced_at = latest_ts
    twin.last_upload_id = upload.id
    twin.updated_by = user_id

    db.commit()
    db.refresh(twin)
    return twin
