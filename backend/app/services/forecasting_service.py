from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import numpy as np
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ml.evaluate_forecasting import backtest_trend_forecast
from app.models.equipment import Equipment
from app.models.fault_detection import AnomalyDetectionRecord, FaultDetectionRun
from app.models.forecasting import SensorForecastRun
from app.models.ingestion import SensorReading, SensorUpload
from app.models.quality import CleanedSensorReading, QualityReport, QualityThreshold
from app.schemas.forecasting import GenerateForecastRequest


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def generate_sensor_forecast(
    db: Session,
    payload: GenerateForecastRequest,
    user_id: int,
) -> SensorForecastRun:
    eq = db.get(Equipment, payload.equipment_id)
    if not eq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    # Resolve target upload (explicit or latest for equipment)
    upload = (
        db.get(SensorUpload, payload.upload_id)
        if payload.upload_id
        else db.scalar(
            select(SensorUpload)
            .where(
                SensorUpload.equipment_id == payload.equipment_id,
                SensorUpload.status.in_(["imported", "imported_with_warnings"]),
            )
            .order_by(SensorUpload.created_at.desc())
            .limit(1)
        )
    )
    if not upload:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No imported sensor dataset found for this equipment.",
        )

    latest_q = db.scalar(
        select(QualityReport)
        .where(QualityReport.upload_id == upload.id)
        .order_by(QualityReport.analyzed_at.desc())
        .limit(1)
    )

    series_points: list[tuple[datetime, float, str]] = []
    if latest_q:
        cleaned = list(
            db.scalars(
                select(CleanedSensorReading)
                .where(
                    CleanedSensorReading.report_id == latest_q.id,
                    CleanedSensorReading.sensor_name == payload.target_sensor,
                )
                .order_by(CleanedSensorReading.timestamp.asc())
            ).all()
        )
        for r in cleaned:
            if r.cleaned_value is not None:
                series_points.append((_ensure_utc(r.timestamp), float(r.cleaned_value), r.sensor_type))

    if not series_points:
        raw_rows = list(
            db.scalars(
                select(SensorReading)
                .where(
                    SensorReading.upload_id == upload.id,
                    SensorReading.sensor_name == payload.target_sensor,
                    SensorReading.is_valid.is_(True),
                    SensorReading.is_duplicate.is_(False),
                    SensorReading.timestamp.is_not(None),
                    SensorReading.numeric_value.is_not(None),
                )
                .order_by(SensorReading.timestamp.asc())
            ).all()
        )
        for r in raw_rows:
            series_points.append((_ensure_utc(r.timestamp), float(r.numeric_value), r.sensor_type))  # type: ignore[arg-type]

    if not series_points:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No valid time-series readings found for sensor '{payload.target_sensor}'.",
        )

    times = [p[0] for p in series_points]
    vals = np.array([p[1] for p in series_points], dtype=float)
    sensor_type = series_points[0][2]

    # Check Module 06 anomaly history for this equipment/upload
    latest_det = db.scalar(
        select(FaultDetectionRun)
        .where(FaultDetectionRun.upload_id == upload.id)
        .order_by(FaultDetectionRun.created_at.desc())
        .limit(1)
    )
    anomaly_count = latest_det.anomaly_count if latest_det else 0

    limitations: list[str] = []
    insufficient_history = len(vals) < 8
    if insufficient_history:
        limitations.append(
            f"Insufficient history ({len(vals)} samples < 8 minimum recommended). "
            "Forecast uncertainty intervals are widened and long-horizon extrapolation is unreliable."
        )

    q_score = latest_q.overall_score if latest_q else None
    quality_inflation = 1.0
    if q_score is None:
        quality_inflation = 1.35
        limitations.append(
            "No Module 04 quality report found; uncertainty bounds widened by 35% to account for unverified data quality."
        )
    elif q_score < 75.0:
        quality_inflation = round(1.0 + (75.0 - q_score) / 50.0, 2)
        limitations.append(
            f"Data quality score is {q_score}/100; prediction intervals widened by {(quality_inflation - 1.0)*100:.0f}%."
        )

    baseline_mean = float(np.mean(vals[: max(1, len(vals) // 2)]))
    baseline_std = float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0
    current_val = float(vals[-1])

    # Compute time-indexed regression in hours
    t_hours = np.array([(t - times[0]).total_seconds() / 3600.0 for t in times], dtype=float)
    if len(vals) >= 3 and t_hours[-1] > 0:
        slope_per_hr, intercept = np.polyfit(t_hours, vals, 1)
        fitted = slope_per_hr * t_hours + intercept
        resid_std = float(np.std(vals - fitted, ddof=1)) if len(vals) > 2 else max(baseline_std, 1e-3)
    else:
        slope_per_hr = 0.0
        resid_std = max(baseline_std, abs(current_val) * 0.05, 0.5)

    resid_std = max(resid_std, 1e-3)
    step_hours = payload.step_minutes / 60.0
    last_time = times[-1]
    last_t_hr = float(t_hours[-1])

    forecast_points: list[dict[str, Any]] = []
    for step in range(1, payload.horizon_steps + 1):
        dt_future = last_time + timedelta(minutes=payload.step_minutes * step)
        # Damped drift prevents unphysical runaway extrapolation
        eff_delta_hr = step_hours * sum(0.92 ** k for k in range(step))
        pred_val = current_val + float(slope_per_hr) * eff_delta_hr
        half_width = 1.96 * resid_std * np.sqrt(1.0 + step / max(len(vals), 4)) * quality_inflation
        if insufficient_history:
            half_width *= 1.5
        lower = pred_val - half_width
        upper = pred_val + half_width

        deviation_z = abs(pred_val - baseline_mean) / max(baseline_std, 1e-3)
        forecast_points.append(
            {
                "step": step,
                "timestamp": dt_future.isoformat(),
                "predicted_value": round(float(pred_val), 3),
                "lower_bound": round(float(lower), 3),
                "upper_bound": round(float(upper), 3),
                "baseline_mean": round(baseline_mean, 3),
                "risk_flag": deviation_z > 2.5,
            }
        )

    # Risk trend classification
    slope_significance = abs(float(slope_per_hr)) / max(resid_std, 1e-3)
    current_z = abs(current_val - baseline_mean) / max(baseline_std, 1e-3)
    if slope_significance > 0.35 or current_z > 2.5 or anomaly_count >= 3:
        risk_trend = "increasing_risk"
    elif slope_significance > 0.12 or current_z > 1.5 or anomaly_count > 0:
        risk_trend = "watch"
    else:
        risk_trend = "stable"

    # Conditional RUL estimation — ONLY when dataset supports it (sufficient history + clear degradation toward threshold)
    thresh_row = db.scalar(
        select(QualityThreshold).where(
            QualityThreshold.sensor_type == sensor_type,
            QualityThreshold.equipment_id.is_(None),
        )
    )
    upper_crit = payload.critical_upper_threshold
    lower_crit = payload.critical_lower_threshold
    if upper_crit is None and thresh_row is not None and sensor_type in {"temperature", "vibration", "pressure", "energy_consumption"}:
        upper_crit = float(thresh_row.max_valid)

    rul_supported = False
    rul_est: Optional[float] = None
    rul_ci: Optional[dict[str, Any]] = None
    rul_note = (
        "Remaining Useful Life (RUL) is NOT estimated: dataset lacks sufficient sustained run-to-failure "
        "degradation history or validated failure threshold. Never inventing an exact failure date or probability."
    )

    if not insufficient_history and len(vals) >= 15 and t_hours[-1] >= 1.0:
        if upper_crit is not None and slope_per_hr > 0.05 and current_val < upper_crit:
            hours_to_limit = (upper_crit - current_val) / float(slope_per_hr)
            if 0 < hours_to_limit <= 2400:
                rul_supported = True
                rul_est = round(float(hours_to_limit), 1)
                low_hr = round(max(0.5, hours_to_limit * 0.65), 1)
                high_hr = round(hours_to_limit * 1.45, 1)
                rul_ci = {
                    "lower_hours": low_hr,
                    "upper_hours": high_hr,
                    "threshold_value": upper_crit,
                    "method": "unvalidated_linear_degradation_envelope",
                }
                rul_note = (
                    f"Conditional trend-to-threshold window [{low_hr}h, {high_hr}h] until reaching {upper_crit}. "
                    "This is an uncalibrated trend extrapolation, NOT an exact failure date or survival probability."
                )
        elif lower_crit is not None and slope_per_hr < -0.05 and current_val > lower_crit:
            hours_to_limit = (current_val - lower_crit) / abs(float(slope_per_hr))
            if 0 < hours_to_limit <= 2400:
                rul_supported = True
                rul_est = round(float(hours_to_limit), 1)
                low_hr = round(max(0.5, hours_to_limit * 0.65), 1)
                high_hr = round(hours_to_limit * 1.45, 1)
                rul_ci = {
                    "lower_hours": low_hr,
                    "upper_hours": high_hr,
                    "threshold_value": lower_crit,
                    "method": "unvalidated_linear_degradation_envelope",
                }
                rul_note = (
                    f"Conditional trend-to-threshold window [{low_hr}h, {high_hr}h] until reaching {lower_crit}. "
                    "This is an uncalibrated trend extrapolation, NOT an exact failure date or survival probability."
                )

    if not rul_supported:
        limitations.append(rul_note)

    eval_metrics = backtest_trend_forecast(vals, horizon=min(4, max(1, len(vals) // 4)))
    if not eval_metrics.get("evaluated"):
        limitations.append(str(eval_metrics.get("reason", "Backtest evaluation skipped.")))

    existing_count = len(
        list(
            db.scalars(
                select(SensorForecastRun.id).where(
                    SensorForecastRun.equipment_id == payload.equipment_id,
                    SensorForecastRun.target_sensor == payload.target_sensor,
                )
            ).all()
        )
    )
    version = f"v1.{existing_count + 1}"

    run = SensorForecastRun(
        equipment_id=payload.equipment_id,
        upload_id=upload.id,
        quality_report_id=latest_q.id if latest_q else None,
        forecast_version=version,
        target_sensor=payload.target_sensor,
        horizon_steps=payload.horizon_steps,
        step_minutes=payload.step_minutes,
        baseline_mean=round(baseline_mean, 3),
        baseline_std=round(baseline_std, 3),
        current_value=round(current_val, 3),
        degradation_slope_per_hour=round(float(slope_per_hr), 5),
        risk_trend=risk_trend,
        rul_supported=rul_supported,
        rul_estimate_hours=rul_est,
        rul_confidence_interval=rul_ci,
        rul_limitation_note=rul_note,
        data_quality_score=q_score,
        insufficient_history=insufficient_history,
        limitations=limitations,
        forecast_points=forecast_points,
        evaluation_metrics=eval_metrics,
        created_by=user_id,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run
