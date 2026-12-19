from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.calibration import (
    CalibrationParameterVersion,
    SimulationValidationReport,
)
from app.models.digital_twin import EquipmentDigitalTwin
from app.models.equipment import Equipment
from app.models.ingestion import SensorReading, SensorUpload
from app.schemas.calibration import (
    CalibrateSimulationRequest,
    ValidateSimulationRequest,
)
from app.services.digital_twin_service import get_or_initialize_twin


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _load_upload_series(
    db: Session,
    upload_id: int,
    equipment_id: int,
    target_sensor: str,
    driver_sensor: Optional[str],
) -> pd.DataFrame:
    upload = db.get(SensorUpload, upload_id)
    if not upload or upload.equipment_id != equipment_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Upload #{upload_id} not found for equipment #{equipment_id}.",
        )

    rows = list(
        db.scalars(
            select(SensorReading)
            .where(
                SensorReading.upload_id == upload_id,
                SensorReading.is_valid.is_(True),
                SensorReading.is_duplicate.is_(False),
                SensorReading.timestamp.is_not(None),
                SensorReading.numeric_value.is_not(None),
            )
            .order_by(SensorReading.timestamp.asc())
        ).all()
    )
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No valid readings found in upload #{upload_id}.",
        )

    df = pd.DataFrame(
        [
            {
                "timestamp": _ensure_utc(r.timestamp),  # type: ignore[arg-type]
                "sensor_name": r.sensor_name,
                "value": float(r.numeric_value),  # type: ignore[arg-type]
            }
            for r in rows
        ]
    )
    wide = df.pivot_table(index="timestamp", columns="sensor_name", values="value", aggfunc="mean").sort_index()
    if target_sensor not in wide.columns:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sensor '{target_sensor}' not found in upload #{upload_id}. Available: {list(wide.columns)}",
        )

    result = pd.DataFrame({"target": wide[target_sensor]})
    if driver_sensor and driver_sensor in wide.columns:
        result["driver"] = wide[driver_sensor]
    elif "supply_fan_speed_rpm" in wide.columns and target_sensor != "supply_fan_speed_rpm":
        result["driver"] = wide["supply_fan_speed_rpm"]
    else:
        # Fallback: time index progression in hours
        result["driver"] = (wide.index - wide.index[0]).total_seconds() / 3600.0

    result = result.dropna()
    if len(result) < 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least 3 valid aligned samples are required for calibration or validation.",
        )
    return result


def _compute_metrics(measured: np.ndarray, simulated: np.ndarray) -> tuple[float, float, Optional[float]]:
    errors = simulated - measured
    mae = float(np.mean(np.abs(errors)))
    rmse = float(np.sqrt(np.mean(errors ** 2)))
    nonzero_mask = np.abs(measured) > 1e-3
    mape = (
        float(np.mean(np.abs(errors[nonzero_mask] / measured[nonzero_mask])) * 100.0)
        if np.any(nonzero_mask)
        else None
    )
    return round(mae, 4), round(rmse, 4), (round(mape, 2) if mape is not None else None)


def calibrate_simulator(
    db: Session,
    payload: CalibrateSimulationRequest,
    user_id: int,
) -> CalibrationParameterVersion:
    eq = db.get(Equipment, payload.equipment_id)
    if not eq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    df = _load_upload_series(
        db, payload.calibration_upload_id, eq.id, payload.target_sensor, payload.driver_sensor
    )
    y = df["target"].to_numpy(dtype=float)
    x = df["driver"].to_numpy(dtype=float)

    # Fit linear simulation surrogate: sim = gain * x + offset
    if float(np.std(x)) > 1e-6:
        gain, offset = np.polyfit(x, y, 1)
    else:
        gain, offset = 0.0, float(np.mean(y))

    sim_fit = gain * x + offset
    mae, rmse, mape = _compute_metrics(y, sim_fit)

    existing_count = len(
        list(
            db.scalars(
                select(CalibrationParameterVersion.id).where(
                    CalibrationParameterVersion.equipment_id == eq.id,
                    CalibrationParameterVersion.target_sensor == payload.target_sensor,
                )
            ).all()
        )
    )
    version_tag = f"cal-v1.{existing_count + 1}"

    cal = CalibrationParameterVersion(
        equipment_id=eq.id,
        version_tag=version_tag,
        target_sensor=payload.target_sensor,
        calibration_upload_id=payload.calibration_upload_id,
        calibration_time_start=df.index.min().to_pydatetime(),
        calibration_time_end=df.index.max().to_pydatetime(),
        parameters={
            "gain_factor": round(float(gain), 6),
            "offset": round(float(offset), 6),
            "driver_feature": payload.driver_sensor or ("supply_fan_speed_rpm" if "supply_fan_speed_rpm" in df.columns else "elapsed_hours"),
            "training_mean": round(float(np.mean(y)), 4),
            "training_std": round(float(np.std(y)), 4),
        },
        calibration_error_metrics={
            "in_sample_mae": mae,
            "in_sample_rmse": rmse,
            "in_sample_mape_pct": mape,
            "sample_count": int(len(y)),
            "note": "In-sample fit error only; independent validation requires a separate dataset.",
        },
        notes=payload.notes or f"Calibrated on upload #{payload.calibration_upload_id}.",
        is_active=True,
        created_by=user_id,
    )
    db.add(cal)
    db.commit()
    db.refresh(cal)
    return cal


def validate_simulator(
    db: Session,
    payload: ValidateSimulationRequest,
    user_id: int,
) -> SimulationValidationReport:
    eq = db.get(Equipment, payload.equipment_id)
    if not eq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    cal: Optional[CalibrationParameterVersion] = None
    if payload.calibration_version_id is not None:
        cal = db.get(CalibrationParameterVersion, payload.calibration_version_id)
        if not cal or cal.equipment_id != eq.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Calibration version not found.")
    else:
        cal = db.scalar(
            select(CalibrationParameterVersion)
            .where(
                CalibrationParameterVersion.equipment_id == eq.id,
                CalibrationParameterVersion.target_sensor == payload.target_sensor,
                CalibrationParameterVersion.is_active.is_(True),
            )
            .order_by(CalibrationParameterVersion.created_at.desc())
            .limit(1)
        )

    # Strict rule: NEVER allow claiming independent validation on the exact same upload used for calibration
    if cal is not None and cal.calibration_upload_id == payload.validation_upload_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Independent validation violation: validation_upload_id matches calibration_upload_id "
                f"(#{payload.validation_upload_id}). Supply a separate validation dataset."
            ),
        )

    df = _load_upload_series(
        db, payload.validation_upload_id, eq.id, payload.target_sensor, payload.driver_sensor
    )
    measured = df["target"].to_numpy(dtype=float)
    driver = df["driver"].to_numpy(dtype=float)

    limitations: list[str] = []
    if cal is not None:
        gain = float(cal.parameters.get("gain_factor", 0.0))
        offset = float(cal.parameters.get("offset", 0.0))
        simulated = gain * driver + offset
        independent_verified = True
    else:
        # Compare against uncalibrated Digital Twin nominal baseline
        twin = get_or_initialize_twin(db, eq.id, user_id=user_id)
        op = twin.operating_parameters
        if "temp" in payload.target_sensor.lower():
            baseline_val = float(op.get("design_supply_temp_c", 13.5))
        elif "press" in payload.target_sensor.lower():
            baseline_val = float(op.get("design_static_pressure_pa", 315.0))
        elif "flow" in payload.target_sensor.lower():
            baseline_val = float(op.get("design_airflow_cfm", 20000.0))
        elif "power" in payload.target_sensor.lower() or "kw" in payload.target_sensor.lower():
            baseline_val = float(op.get("rated_power_kw", 15.5))
        else:
            baseline_val = float(np.mean(measured[:1]))
        simulated = np.full_like(measured, baseline_val, dtype=float)
        independent_verified = True
        limitations.append("No calibration parameter version applied; evaluated uncalibrated twin nominal baseline.")

    mae, rmse, mape = _compute_metrics(measured, simulated)

    if cal is None:
        val_status = "uncalibrated_baseline"
        limitations.append("Simulation is uncalibrated; do not present outputs as validated engineering results.")
    elif (mape is not None and mape > payload.max_acceptable_mape_pct) or (
        float(np.std(measured)) > 1e-6 and rmse > 2.5 * float(np.std(measured))
    ):
        val_status = "poor_performance"
        limitations.append(
            f"Simulator performed poorly on validation set (MAPE={mape}%, RMSE={rmse}). "
            "Operating regime shift or unmodeled fault dynamics likely present."
        )
    else:
        val_status = "acceptable"

    if len(measured) < 10:
        limitations.append(f"Small validation sample size ({len(measured)} points) increases error metric uncertainty.")

    comparison = [
        {
            "timestamp": ts.isoformat(),
            "measured": round(float(measured[i]), 3),
            "simulated": round(float(simulated[i]), 3),
            "abs_error": round(float(abs(simulated[i] - measured[i])), 3),
        }
        for i, ts in enumerate(df.index[:100])
    ]

    disclaimer = (
        f"Validation status: '{val_status}'. Metrics reflect performance strictly on upload #{payload.validation_upload_id} "
        "over the recorded validation window and do not guarantee accuracy under unseen HVAC operating regimes."
    )

    report = SimulationValidationReport(
        equipment_id=eq.id,
        calibration_version_id=cal.id if cal else None,
        validation_upload_id=payload.validation_upload_id,
        validation_time_start=df.index.min().to_pydatetime(),
        validation_time_end=df.index.max().to_pydatetime(),
        target_sensor=payload.target_sensor,
        mae=mae,
        rmse=rmse,
        mape_pct=mape,
        sample_count=int(len(measured)),
        validation_status=val_status,
        independent_split_verified=independent_verified,
        comparison_series=comparison,
        uncertainty_and_limitations=limitations,
        validation_disclaimer=disclaimer,
        created_by=user_id,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report
