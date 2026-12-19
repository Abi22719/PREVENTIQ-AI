from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.ingestion import SensorReading, SensorUpload
from app.models.quality import (
    CleanedSensorReading,
    QualityReport,
    QualityThreshold,
    QualityWarning,
    SensorQualityScore,
)
from app.schemas.quality import PredictiveQualityContextOut, QualityThresholdCreateOrUpdate
from app.services import governance_service


DEFAULT_HVAC_THRESHOLDS: dict[str, dict[str, Any]] = {
    "temperature": {
        "expected_unit": "°C",
        "min_valid": -40.0,
        "max_valid": 75.0,
        "zscore_threshold": 3.5,
        "iqr_multiplier": 1.8,
        "stuck_window_min_points": 6,
        "stuck_tolerance": 0.001,
        "sudden_shift_sigma": 4.0,
        "drift_slope_threshold": 0.08,
        "max_gap_seconds": 900,
    },
    "humidity": {
        "expected_unit": "%RH",
        "min_valid": 0.0,
        "max_valid": 100.0,
        "zscore_threshold": 3.5,
        "iqr_multiplier": 1.8,
        "stuck_window_min_points": 6,
        "stuck_tolerance": 0.01,
        "sudden_shift_sigma": 4.0,
        "drift_slope_threshold": 0.12,
        "max_gap_seconds": 900,
    },
    "pressure": {
        "expected_unit": "Pa",
        "min_valid": -500.0,
        "max_valid": 5000.0,
        "zscore_threshold": 3.5,
        "iqr_multiplier": 1.8,
        "stuck_window_min_points": 5,
        "stuck_tolerance": 0.01,
        "sudden_shift_sigma": 4.0,
        "drift_slope_threshold": 0.5,
        "max_gap_seconds": 900,
    },
    "airflow": {
        "expected_unit": "CFM",
        "min_valid": 0.0,
        "max_valid": 100000.0,
        "zscore_threshold": 3.5,
        "iqr_multiplier": 1.8,
        "stuck_window_min_points": 6,
        "stuck_tolerance": 0.5,
        "sudden_shift_sigma": 4.0,
        "drift_slope_threshold": 25.0,
        "max_gap_seconds": 900,
    },
    "vibration": {
        "expected_unit": "mm/s",
        "min_valid": 0.0,
        "max_valid": 50.0,
        "zscore_threshold": 3.5,
        "iqr_multiplier": 2.0,
        "stuck_window_min_points": 6,
        "stuck_tolerance": 0.001,
        "sudden_shift_sigma": 4.0,
        "drift_slope_threshold": 0.05,
        "max_gap_seconds": 900,
    },
    "fan_speed": {
        "expected_unit": "RPM",
        "min_valid": 0.0,
        "max_valid": 5000.0,
        "zscore_threshold": 3.5,
        "iqr_multiplier": 1.8,
        "stuck_window_min_points": 8,
        "stuck_tolerance": 0.1,
        "sudden_shift_sigma": 4.5,
        "drift_slope_threshold": 10.0,
        "max_gap_seconds": 900,
    },
    "valve_position": {
        "expected_unit": "%",
        "min_valid": 0.0,
        "max_valid": 100.0,
        "zscore_threshold": 3.5,
        "iqr_multiplier": 2.0,
        "stuck_window_min_points": 10,
        "stuck_tolerance": 0.01,
        "sudden_shift_sigma": 4.5,
        "drift_slope_threshold": 0.5,
        "max_gap_seconds": 900,
    },
    "energy_consumption": {
        "expected_unit": "kW",
        "min_valid": 0.0,
        "max_valid": 2000.0,
        "zscore_threshold": 3.5,
        "iqr_multiplier": 1.8,
        "stuck_window_min_points": 6,
        "stuck_tolerance": 0.005,
        "sudden_shift_sigma": 4.5,
        "drift_slope_threshold": 0.25,
        "max_gap_seconds": 900,
    },
    "other": {
        "expected_unit": "unit",
        "min_valid": -100000.0,
        "max_valid": 100000.0,
        "zscore_threshold": 3.5,
        "iqr_multiplier": 1.8,
        "stuck_window_min_points": 6,
        "stuck_tolerance": 0.0001,
        "sudden_shift_sigma": 4.0,
        "drift_slope_threshold": 0.1,
        "max_gap_seconds": 900,
    },
}


UNIT_COMPATIBILITY = {
    "temperature": {"°C", "°F", "C", "F", "K"},
    "humidity": {"%RH", "%", "RH"},
    "pressure": {"Pa", "kPa", "psi", "bar"},
    "airflow": {"CFM", "L/s", "m³/h"},
    "vibration": {"mm/s", "g"},
    "fan_speed": {"RPM", "Hz", "%"},
    "valve_position": {"%"},
    "energy_consumption": {"kW", "kWh", "W"},
}


def ensure_default_thresholds(db: Session) -> list[QualityThreshold]:
    existing = {
        t.sensor_type: t
        for t in db.scalars(
            select(QualityThreshold).where(QualityThreshold.equipment_id.is_(None))
        ).all()
    }
    changed = False
    for stype, cfg in DEFAULT_HVAC_THRESHOLDS.items():
        if stype not in existing:
            db.add(QualityThreshold(equipment_id=None, sensor_type=stype, **cfg))
            changed = True
    if changed:
        db.commit()
    return list(
        db.scalars(
            select(QualityThreshold)
            .where(QualityThreshold.equipment_id.is_(None))
            .order_by(QualityThreshold.sensor_type)
        ).all()
    )


def upsert_threshold(
    db: Session,
    payload: QualityThresholdCreateOrUpdate,
    user_id: int,
) -> QualityThreshold:
    stmt = select(QualityThreshold).where(QualityThreshold.sensor_type == payload.sensor_type)
    if payload.equipment_id is None:
        stmt = stmt.where(QualityThreshold.equipment_id.is_(None))
    else:
        stmt = stmt.where(QualityThreshold.equipment_id == payload.equipment_id)

    threshold = db.scalar(stmt)
    if threshold:
        for k, v in payload.model_dump().items():
            setattr(threshold, k, v)
        threshold.updated_by = user_id
    else:
        threshold = QualityThreshold(**payload.model_dump(), updated_by=user_id)
        db.add(threshold)

    db.commit()
    db.refresh(threshold)
    return threshold


def _resolve_threshold(db: Session, equipment_id: int, sensor_type: str) -> QualityThreshold:
    ensure_default_thresholds(db)
    eq_override = db.scalar(
        select(QualityThreshold).where(
            QualityThreshold.equipment_id == equipment_id,
            QualityThreshold.sensor_type == sensor_type,
        )
    )
    if eq_override:
        return eq_override
    global_t = db.scalar(
        select(QualityThreshold).where(
            QualityThreshold.equipment_id.is_(None),
            QualityThreshold.sensor_type == sensor_type,
        )
    )
    if global_t:
        return global_t
    return db.scalar(
        select(QualityThreshold).where(
            QualityThreshold.equipment_id.is_(None),
            QualityThreshold.sensor_type == "other",
        )
    )  # type: ignore[return-value]


def _score_to_grade(score: float) -> str:
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 55:
        return "D"
    return "F"


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def run_quality_analysis(db: Session, upload_id: int, user_id: int) -> QualityReport:
    upload = db.get(SensorUpload, upload_id)
    if not upload:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sensor upload not found.")

    all_readings = list(
        db.scalars(
            select(SensorReading)
            .where(SensorReading.upload_id == upload_id)
            .order_by(SensorReading.row_index.asc(), SensorReading.id.asc())
        ).all()
    )
    if not all_readings:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No imported sensor readings exist for this upload. Import the dataset first.",
        )

    by_sensor: dict[str, list[SensorReading]] = defaultdict(list)
    for r in all_readings:
        by_sensor[r.sensor_name].append(r)

    report = QualityReport(
        upload_id=upload.id,
        equipment_id=upload.equipment_id,
        overall_score=100.0,
        trust_grade="A",
        completeness_score=100.0,
        consistency_score=100.0,
        validity_score=100.0,
        timeliness_score=100.0,
        stability_score=100.0,
        total_warnings=0,
        analyzed_by=user_id,
    )
    db.add(report)
    db.flush()

    sensor_score_objs: list[SensorQualityScore] = []
    warnings_objs: list[QualityWarning] = []
    cleaned_objs: list[CleanedSensorReading] = []

    comp_scores: list[float] = []
    cons_scores: list[float] = []
    val_scores: list[float] = []
    time_scores: list[float] = []
    stab_scores: list[float] = []

    for sensor_name, rows in by_sensor.items():
        sensor_type = rows[0].sensor_type
        unit = rows[0].unit
        thresh = _resolve_threshold(db, upload.equipment_id, sensor_type)

        # Deduplicate & sort valid timestamps while preserving original SensorReading untouched
        non_dup_rows = [r for r in rows if not r.is_duplicate]
        ts_rows = [r for r in non_dup_rows if r.timestamp is not None]
        ts_rows.sort(key=lambda r: _ensure_utc(r.timestamp))  # type: ignore[arg-type]

        total_points = len(non_dup_rows)
        missing_points = sum(1 for r in non_dup_rows if r.numeric_value is None or r.timestamp is None)
        missing_rate = (missing_points / total_points) if total_points > 0 else 1.0

        # 1. Missing values warning
        if missing_points > 0:
            valid_times = [_ensure_utc(r.timestamp) for r in ts_rows if r.numeric_value is None and r.timestamp]
            warnings_objs.append(
                QualityWarning(
                    report_id=report.id,
                    sensor_name=sensor_name,
                    warning_type="missing_readings",
                    severity="warning" if missing_rate < 0.2 else "critical",
                    start_time=min(valid_times) if valid_times else None,
                    end_time=max(valid_times) if valid_times else None,
                    affected_count=missing_points,
                    reason=f"{missing_points} of {total_points} reading(s) are missing or non-numeric ({missing_rate*100:.1f}%).",
                    is_potential_fault=missing_rate > 0.35,
                    diagnostic_note="Missing samples are interpolated in the separate cleaned dataset; original records remain untouched.",
                    details={"missing_rate": round(missing_rate, 4)},
                )
            )

        # 2. Irregular timestamp gaps
        gap_events = 0
        if len(ts_rows) >= 3:
            timestamps = [_ensure_utc(r.timestamp) for r in ts_rows]  # type: ignore[arg-type]
            deltas = [(timestamps[i] - timestamps[i - 1]).total_seconds() for i in range(1, len(timestamps))]
            positive_deltas = [d for d in deltas if d > 0]
            median_delta = float(np.median(positive_deltas)) if positive_deltas else 300.0
            gap_limit = max(float(thresh.max_gap_seconds), median_delta * 2.5)
            for i, d in enumerate(deltas, start=1):
                if d > gap_limit:
                    gap_events += 1
                    warnings_objs.append(
                        QualityWarning(
                            report_id=report.id,
                            sensor_name=sensor_name,
                            warning_type="irregular_timestamp",
                            severity="warning",
                            start_time=timestamps[i - 1],
                            end_time=timestamps[i],
                            affected_count=1,
                            reason=f"Sampling gap of {int(d)}s exceeds threshold ({int(gap_limit)}s).",
                            is_potential_fault=False,
                            diagnostic_note="Irregular intervals may stem from BMS polling delays or scheduled equipment shutdown rather than sensor hardware failure.",
                            details={"gap_seconds": d, "median_interval_seconds": median_delta},
                        )
                    )

        # 3. Unit consistency & range checks
        unit_consistent = True
        allowed_units = UNIT_COMPATIBILITY.get(sensor_type)
        if allowed_units and unit != "unknown" and unit not in allowed_units:
            unit_consistent = False
        elif thresh.expected_unit and unit != thresh.expected_unit and unit != "unit":
            # Different unit in same family (e.g. °F vs expected °C)
            unit_consistent = False
            warnings_objs.append(
                QualityWarning(
                    report_id=report.id,
                    sensor_name=sensor_name,
                    warning_type="inconsistent_unit",
                    severity="warning",
                    start_time=_ensure_utc(ts_rows[0].timestamp) if ts_rows else None,
                    end_time=_ensure_utc(ts_rows[-1].timestamp) if ts_rows else None,
                    affected_count=len(ts_rows),
                    reason=f"Detected unit '{unit}' differs from configured expected unit '{thresh.expected_unit}' for {sensor_type}.",
                    is_potential_fault=False,
                    diagnostic_note="Verify BMS engineering unit scaling before passing values into diagnostic thresholds.",
                    details={"detected_unit": unit, "expected_unit": thresh.expected_unit},
                )
            )

        numeric_rows = [r for r in ts_rows if r.numeric_value is not None]
        values = np.array([float(r.numeric_value) for r in numeric_rows], dtype=float)
        times = [_ensure_utc(r.timestamp) for r in numeric_rows]  # type: ignore[arg-type]

        range_violations = 0
        range_bad_indices: set[int] = set()
        for idx, val in enumerate(values):
            if val < thresh.min_valid or val > thresh.max_valid:
                range_violations += 1
                range_bad_indices.add(idx)

        if range_violations > 0:
            bad_times = [times[i] for i in sorted(range_bad_indices)]
            warnings_objs.append(
                QualityWarning(
                    report_id=report.id,
                    sensor_name=sensor_name,
                    warning_type="suspicious_range",
                    severity="critical" if range_violations > 2 else "warning",
                    start_time=min(bad_times),
                    end_time=max(bad_times),
                    affected_count=range_violations,
                    reason=f"{range_violations} reading(s) outside expected physical range [{thresh.min_valid}, {thresh.max_valid}] {thresh.expected_unit}.",
                    is_potential_fault=True,
                    diagnostic_note="Extreme out-of-range values may indicate wiring/calibration fault or unit mismatch; review before diagnosing HVAC mechanical fault.",
                    details={"min_valid": thresh.min_valid, "max_valid": thresh.max_valid},
                )
            )

        # 4. Statistical Outliers (Modified Z-score via MAD + IQR)
        outlier_indices: set[int] = set()
        if len(values) >= 5:
            median = float(np.median(values))
            mad = float(np.median(np.abs(values - median)))
            q1, q3 = float(np.percentile(values, 25)), float(np.percentile(values, 75))
            iqr = q3 - q1
            iqr_low = q1 - thresh.iqr_multiplier * iqr
            iqr_high = q3 + thresh.iqr_multiplier * iqr

            for idx, val in enumerate(values):
                mod_z = (0.6745 * abs(val - median) / mad) if mad > 1e-9 else 0.0
                is_iqr_out = iqr > 1e-9 and (val < iqr_low or val > iqr_high)
                is_mad_out = mod_z > thresh.zscore_threshold
                # Flag as statistical outlier when both or strong MAD triggers (reduces false alarms on normal HVAC load swings)
                if (is_mad_out and is_iqr_out) or (mod_z > thresh.zscore_threshold * 1.4):
                    outlier_indices.add(idx)

            if outlier_indices:
                out_times = [times[i] for i in sorted(outlier_indices)]
                warnings_objs.append(
                    QualityWarning(
                        report_id=report.id,
                        sensor_name=sensor_name,
                        warning_type="statistical_outlier",
                        severity="info" if len(outlier_indices) == 1 else "warning",
                        start_time=min(out_times),
                        end_time=max(out_times),
                        affected_count=len(outlier_indices),
                        reason=f"Detected {len(outlier_indices)} statistical outlier(s) via robust MAD Z-score (>{thresh.zscore_threshold}) and IQR bounds.",
                        is_potential_fault=False,
                        diagnostic_note="Unusual reading flagged for context — transient HVAC startups, setpoint steps, or load spikes are NOT automatically classified as sensor faults.",
                        details={"outlier_values": [float(values[i]) for i in sorted(outlier_indices)[:10]]},
                    )
                )

        # 5. Stuck sensor / constant readings detection
        stuck_segments = 0
        stuck_indices: set[int] = set()
        min_pts = thresh.stuck_window_min_points
        if len(values) >= min_pts:
            run_start = 0
            for i in range(1, len(values) + 1):
                still_flat = i < len(values) and abs(values[i] - values[run_start]) <= thresh.stuck_tolerance
                if not still_flat:
                    run_len = i - run_start
                    if run_len >= min_pts:
                        # Avoid flagging expected zero state on fan_speed / airflow / energy (system simply off)
                        is_expected_off = sensor_type in {"fan_speed", "airflow", "energy_consumption", "valve_position"} and abs(values[run_start]) <= 1e-6
                        if not is_expected_off:
                            stuck_segments += 1
                            for k in range(run_start, i):
                                stuck_indices.add(k)
                            warnings_objs.append(
                                QualityWarning(
                                    report_id=report.id,
                                    sensor_name=sensor_name,
                                    warning_type="stuck_sensor",
                                    severity="warning",
                                    start_time=times[run_start],
                                    end_time=times[i - 1],
                                    affected_count=run_len,
                                    reason=f"Constant reading ({values[run_start]:.3f} {unit}) repeated for {run_len} consecutive samples.",
                                    is_potential_fault=run_len >= min_pts * 2,
                                    diagnostic_note="Could indicate a frozen transmitter or stale BMS cache; verify steady-state load before assuming sensor failure.",
                                    details={"constant_value": float(values[run_start]), "run_length": run_len},
                                )
                            )
                    run_start = i

        # 6. Sudden sensor shifts
        shift_events = 0
        if len(values) >= 6:
            diffs = np.abs(np.diff(values))
            diff_med = float(np.median(diffs))
            diff_mad = float(np.median(np.abs(diffs - diff_med)))
            scale = max(diff_mad * 1.4826, float(np.std(diffs)) * 0.5, 1e-6)
            for i, d in enumerate(diffs, start=1):
                if i not in outlier_indices and (i - 1) not in outlier_indices:
                    if d > thresh.sudden_shift_sigma * scale and d > thresh.stuck_tolerance * 10:
                        shift_events += 1
                        warnings_objs.append(
                            QualityWarning(
                                report_id=report.id,
                                sensor_name=sensor_name,
                                warning_type="sudden_shift",
                                severity="info",
                                start_time=times[i - 1],
                                end_time=times[i],
                                affected_count=2,
                                reason=f"Sudden step change of {d:.2f} {unit} between consecutive samples.",
                                is_potential_fault=False,
                                diagnostic_note="Step shift may correspond to normal mode transition (economizer changeover, chiller staging) rather than sensor fault.",
                                details={"delta": float(d), "from_val": float(values[i - 1]), "to_val": float(values[i])},
                            )
                        )

        # 7. Potential sensor drift (trend slope over time)
        drift_detected = False
        if len(values) >= 8:
            t_minutes = np.array([(t - times[0]).total_seconds() / 60.0 for t in times], dtype=float)
            if t_minutes[-1] > 0:
                slope = float(np.polyfit(t_minutes, values, 1)[0])
                # Exclude outliers from drift check
                clean_mask = np.array([i not in outlier_indices and i not in range_bad_indices for i in range(len(values))])
                if clean_mask.sum() >= 6:
                    slope = float(np.polyfit(t_minutes[clean_mask], values[clean_mask], 1)[0])
                if abs(slope) >= thresh.drift_slope_threshold:
                    drift_detected = True
                    warnings_objs.append(
                        QualityWarning(
                            report_id=report.id,
                            sensor_name=sensor_name,
                            warning_type="sensor_drift",
                            severity="info",
                            start_time=times[0],
                            end_time=times[-1],
                            affected_count=len(values),
                            reason=f"Sustained monotonic trend detected (slope {slope:+.4f} {unit}/min).",
                            is_potential_fault=False,
                            diagnostic_note="Sustained drift can reflect ambient weather warming, coil fouling, or calibration drift — correlate with paired sensors before flagging sensor failure.",
                            details={"slope_per_min": round(slope, 5)},
                        )
                    )

        # 8. Build separate cleaned_sensor_readings (preserving original SensorReading unchanged)
        # First pass: compute clean series over ts_rows (interpolating missing / extreme range spikes only if needed, keeping normal transients!)
        raw_series_vals: list[Optional[float]] = []
        raw_flags: list[str] = []
        raw_actions: list[str] = []

        # Map SensorReading id -> outlier/stuck/range status
        nr_index_map = {numeric_rows[i].id: i for i in range(len(numeric_rows))}
        for r in ts_rows:
            if r.numeric_value is None:
                raw_series_vals.append(None)
                raw_flags.append("missing_imputed")
                raw_actions.append("interpolated")
            else:
                idx = nr_index_map[r.id]
                val = float(r.numeric_value)
                if idx in range_bad_indices:
                    raw_series_vals.append(None)  # replace physically impossible reading via interpolation
                    raw_flags.append("range_warning")
                    raw_actions.append("interpolated")
                elif idx in outlier_indices:
                    # Keep unusual reading in cleaned data when physically plausible, only flag it!
                    raw_series_vals.append(val)
                    raw_flags.append("outlier_flagged")
                    raw_actions.append("flagged_outlier_kept")
                elif idx in stuck_indices:
                    raw_series_vals.append(val)
                    raw_flags.append("stuck_flagged")
                    raw_actions.append("kept")
                else:
                    raw_series_vals.append(val)
                    raw_flags.append("ok")
                    raw_actions.append("kept")

        # Linearly interpolate None slots cleanly
        arr = np.array([np.nan if v is None else v for v in raw_series_vals], dtype=float)
        valid_idx = np.where(~np.isnan(arr))[0]
        if len(valid_idx) > 0:
            all_idx = np.arange(len(arr))
            interp_arr = np.interp(all_idx, valid_idx, arr[valid_idx])
        else:
            interp_arr = arr

        for i, r in enumerate(ts_rows):
            cleaned_val = None if np.isnan(interp_arr[i]) else round(float(interp_arr[i]), 4)
            cleaned_objs.append(
                CleanedSensorReading(
                    report_id=report.id,
                    original_reading_id=r.id,
                    equipment_id=upload.equipment_id,
                    timestamp=_ensure_utc(r.timestamp),  # type: ignore[arg-type]
                    sensor_name=sensor_name,
                    sensor_type=sensor_type,
                    unit=unit,
                    original_value=r.numeric_value,
                    cleaned_value=cleaned_val,
                    cleaning_action=raw_actions[i],
                    quality_flag=raw_flags[i],
                )
            )

        # 9. Transparent per-sensor quality score (0..100)
        outlier_rate = (len(outlier_indices) / len(values)) if len(values) > 0 else 0.0
        s_comp = max(0.0, 100.0 * (1.0 - missing_rate))
        s_cons = 100.0 if unit_consistent else 70.0
        range_rate = (range_violations / len(values)) if len(values) > 0 else 0.0
        s_val = max(0.0, 100.0 * (1.0 - range_rate * 2.0))
        s_time = max(0.0, 100.0 - gap_events * 10.0)
        s_stab = max(0.0, 100.0 - outlier_rate * 120.0 - stuck_segments * 12.0 - shift_events * 4.0 - (6.0 if drift_detected else 0.0))

        sensor_overall = round(
            0.25 * s_comp + 0.20 * s_val + 0.15 * s_time + 0.20 * s_cons + 0.20 * s_stab,
            2,
        )
        comp_scores.append(s_comp)
        cons_scores.append(s_cons)
        val_scores.append(s_val)
        time_scores.append(s_time)
        stab_scores.append(s_stab)

        stats_dict = {}
        if len(values) > 0:
            stats_dict = {
                "count": int(len(values)),
                "mean": round(float(np.mean(values)), 3),
                "std": round(float(np.std(values)), 3),
                "min": round(float(np.min(values)), 3),
                "max": round(float(np.max(values)), 3),
                "median": round(float(np.median(values)), 3),
            }

        sensor_score_objs.append(
            SensorQualityScore(
                report_id=report.id,
                sensor_name=sensor_name,
                sensor_type=sensor_type,
                unit=unit,
                quality_score=sensor_overall,
                missing_rate=round(missing_rate, 4),
                outlier_rate=round(outlier_rate, 4),
                stuck_segments=stuck_segments,
                shift_events=shift_events,
                drift_detected=drift_detected,
                unit_consistent=unit_consistent,
                range_violations=range_violations,
                stats=stats_dict,
            )
        )

    c_score = round(float(np.mean(comp_scores)) if comp_scores else 0.0, 2)
    k_score = round(float(np.mean(cons_scores)) if cons_scores else 0.0, 2)
    v_score = round(float(np.mean(val_scores)) if val_scores else 0.0, 2)
    t_score = round(float(np.mean(time_scores)) if time_scores else 0.0, 2)
    s_score = round(float(np.mean(stab_scores)) if stab_scores else 0.0, 2)

    overall = round(0.25 * c_score + 0.20 * v_score + 0.15 * t_score + 0.20 * k_score + 0.20 * s_score, 2)
    report.completeness_score = c_score
    report.consistency_score = k_score
    report.validity_score = v_score
    report.timeliness_score = t_score
    report.stability_score = s_score
    report.overall_score = overall
    report.trust_grade = _score_to_grade(overall)
    report.total_warnings = len(warnings_objs)
    report.summary = {
        "sensors_analyzed": len(sensor_score_objs),
        "cleaned_records_generated": len(cleaned_objs),
        "potential_fault_warnings": sum(1 for w in warnings_objs if w.is_potential_fault),
        "informational_or_operational_warnings": sum(1 for w in warnings_objs if not w.is_potential_fault),
    }
    report.score_breakdown = {
        "weights": {
            "completeness": 0.25,
            "validity": 0.20,
            "consistency": 0.20,
            "stability": 0.20,
            "timeliness": 0.15,
        },
        "formula": "0.25*completeness + 0.20*validity + 0.20*consistency + 0.20*stability + 0.15*timeliness",
    }

    db.add_all(sensor_score_objs)
    db.add_all(warnings_objs)
    db.bulk_save_objects(cleaned_objs)
    if overall < 75.0 or report.summary.get("potential_fault_warnings", 0) > 0:
        governance_service.create_notification(
            db,
            category="quality_warning",
            severity="critical" if overall < 60.0 else "warning",
            title=f"Sensor Trust Alert — Equipment #{upload.equipment_id}",
            message=f"Quality score {overall}/100 (Grade {report.trust_grade}) with {report.total_warnings} warning(s) on upload #{upload.id}.",
            equipment_id=upload.equipment_id,
            link_path="/quality",
        )
    db.commit()

    return get_quality_report_or_404(db, report.id)


def get_quality_report_or_404(db: Session, report_id: int) -> QualityReport:
    report = db.scalar(
        select(QualityReport)
        .options(
            joinedload(QualityReport.sensor_scores),
            joinedload(QualityReport.warnings),
        )
        .where(QualityReport.id == report_id)
    )
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quality report not found.")
    return report


def get_predictive_quality_context(
    db: Session,
    equipment_id: int,
    min_score: float = 60.0,
) -> PredictiveQualityContextOut:
    """
    Interface consumed by the predictive engine before generating diagnoses.
    Provides transparent trust score, per-sensor trust breakdown, and active warnings.
    """
    latest = db.scalar(
        select(QualityReport)
        .options(
            joinedload(QualityReport.sensor_scores),
            joinedload(QualityReport.warnings),
        )
        .where(QualityReport.equipment_id == equipment_id)
        .order_by(QualityReport.analyzed_at.desc())
        .limit(1)
    )
    if not latest:
        return PredictiveQualityContextOut(
            equipment_id=equipment_id,
            has_quality_report=False,
            trusted_for_diagnosis=False,
            minimum_recommended_score=min_score,
            advisory_message="No quality report has been generated for this equipment yet. Run Sensor Trust Engine analysis before predictive diagnosis.",
        )

    potential_faults = sum(1 for w in latest.warnings if w.is_potential_fault)
    trusted = latest.overall_score >= min_score
    advisory = (
        f"Data quality score {latest.overall_score}/100 (Grade {latest.trust_grade}) meets minimum trust threshold ({min_score})."
        if trusted
        else f"Data quality score {latest.overall_score}/100 (Grade {latest.trust_grade}) is below recommended trust threshold ({min_score}). Inspect warnings before acting on diagnoses."
    )
    return PredictiveQualityContextOut(
        equipment_id=equipment_id,
        has_quality_report=True,
        report_id=latest.id,
        upload_id=latest.upload_id,
        overall_score=latest.overall_score,
        trust_grade=latest.trust_grade,
        trusted_for_diagnosis=trusted,
        minimum_recommended_score=min_score,
        total_warnings=latest.total_warnings,
        potential_fault_warnings=potential_faults,
        sensor_scores=latest.sensor_scores,  # type: ignore[arg-type]
        warnings=latest.warnings,  # type: ignore[arg-type]
        advisory_message=advisory,
    )
