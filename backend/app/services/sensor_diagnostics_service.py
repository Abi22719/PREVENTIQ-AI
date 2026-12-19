from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.edge import EdgeGateway
from app.models.equipment import Equipment
from app.models.ingestion import SensorReading, SensorUpload
from app.models.quality import QualityReport, QualityThreshold
from app.models.sensor_diagnostics import SensorDiagnosticAssessment
from app.schemas.sensor_diagnostics import RunSensorDiagnosticsRequest
from app.services.quality_service import ensure_default_thresholds


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def run_sensor_vs_equipment_diagnostics(
    db: Session,
    payload: RunSensorDiagnosticsRequest,
    user_id: int,
) -> list[SensorDiagnosticAssessment]:
    eq = db.get(Equipment, payload.equipment_id)
    if not eq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    ensure_default_thresholds(db)
    upload = (
        db.get(SensorUpload, payload.upload_id)
        if payload.upload_id
        else db.scalar(
            select(SensorUpload)
            .where(
                SensorUpload.equipment_id == eq.id,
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

    readings = list(
        db.scalars(
            select(SensorReading)
            .where(SensorReading.upload_id == upload.id)
            .order_by(SensorReading.row_index.asc())
        ).all()
    )
    if not readings:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No sensor readings in upload.")

    by_sensor: dict[str, list[SensorReading]] = defaultdict(list)
    for r in readings:
        if not r.is_duplicate:
            by_sensor[r.sensor_name].append(r)

    thresholds = {
        t.sensor_type: t
        for t in db.scalars(
            select(QualityThreshold).where(QualityThreshold.equipment_id.is_(None))
        ).all()
    }
    gateway = db.scalar(select(EdgeGateway).where(EdgeGateway.equipment_id == eq.id).limit(1))
    comm_offline = bool(gateway and (not gateway.internet_connected or gateway.connectivity_status == "offline"))

    latest_q = db.scalar(
        select(QualityReport).where(QualityReport.upload_id == upload.id).order_by(QualityReport.analyzed_at.desc()).limit(1)
    )

    # Compute per-sensor abnormality count across dataset for cross-sensor correlation
    sensor_anomaly_flags: dict[str, bool] = {}
    for sname, srows in by_sensor.items():
        vals = [float(r.numeric_value) for r in srows if r.numeric_value is not None]
        if len(vals) >= 4:
            arr = np.array(vals)
            med = float(np.median(arr))
            mad = float(np.median(np.abs(arr - med))) or float(np.std(arr)) or 1.0
            max_z = float(np.max(np.abs(arr - med) / (mad * 1.4826)))
            sensor_anomaly_flags[sname] = max_z > 3.5
        else:
            sensor_anomaly_flags[sname] = False

    corroborated_abnormal_count = sum(1 for v in sensor_anomaly_flags.values() if v)
    assessments: list[SensorDiagnosticAssessment] = []

    for sname, srows in by_sensor.items():
        stype = srows[0].sensor_type
        thresh = thresholds.get(stype) or thresholds.get("other")
        total = len(srows)
        missing_count = sum(1 for r in srows if r.numeric_value is None or r.timestamp is None)
        missing_rate = missing_count / max(total, 1)

        ts_rows = sorted(
            [r for r in srows if r.timestamp is not None],
            key=lambda r: _ensure_utc(r.timestamp),  # type: ignore[arg-type]
        )
        num_vals = [float(r.numeric_value) for r in ts_rows if r.numeric_value is not None]

        # Check communication gaps / sudden disconnection
        max_gap_sec = 0.0
        if len(ts_rows) >= 2:
            ts_list = [_ensure_utc(r.timestamp) for r in ts_rows]  # type: ignore[arg-type]
            gaps = [(ts_list[i] - ts_list[i - 1]).total_seconds() for i in range(1, len(ts_list))]
            max_gap_sec = max(gaps, default=0.0)
        gap_limit = float(thresh.max_gap_seconds) if thresh else 900.0

        # Check frozen readings
        max_const_run = 1
        cur_run = 1
        for i in range(1, len(num_vals)):
            if abs(num_vals[i] - num_vals[i - 1]) <= (thresh.stuck_tolerance if thresh else 1e-4):
                cur_run += 1
                max_const_run = max(max_const_run, cur_run)
            else:
                cur_run = 1
        is_frozen = max_const_run >= (thresh.stuck_window_min_points if thresh else 5) and (
            len(num_vals) == 0 or abs(num_vals[-1]) > 1e-6
        )

        # Check unrealistic out-of-range spikes
        range_bad = 0
        if thresh and num_vals:
            range_bad = sum(1 for v in num_vals if v < thresh.min_valid or v > thresh.max_valid)

        # Classify cleanly across the 6 diagnostic categories
        evidence: list[str] = []
        steps: list[str] = []

        if comm_offline or max_gap_sec > gap_limit * 2.0:
            sensor_status = "communication_loss"
            eq_status = "unknown"
            classification = "sensor_communication_failure"
            issue = f"Sudden telemetry gap ({int(max_gap_sec)}s) or gateway offline state detected."
            evidence.append(f"Max timestamp gap: {int(max_gap_sec)}s (threshold {int(gap_limit)}s).")
            if comm_offline:
                evidence.append("Associated edge gateway reports offline/disconnected state.")
            steps = [
                "Inspect BMS/Modbus/BACnet field bus wiring and gateway power.",
                "Do NOT assume equipment mechanical failure from telemetry dropout.",
            ]
            conf = 0.86
        elif missing_rate > 0.25 or len(num_vals) < 3:
            sensor_status = "missing_data"
            eq_status = "unknown"
            classification = "missing_sensor_data"
            issue = f"High missing data rate ({missing_rate*100:.1f}%) or insufficient readings ({len(num_vals)})."
            evidence.append(f"{missing_count} of {total} samples lack valid timestamps or numeric values.")
            steps = ["Verify data logger polling interval and CSV/JSON export completeness."]
            conf = 0.82
        elif is_frozen:
            sensor_status = "frozen"
            eq_status = "unknown"
            classification = "faulty_sensor"
            issue = f"Frozen constant reading repeated for {max_const_run} consecutive samples."
            evidence.append(f"Sensor '{sname}' held constant value {num_vals[-1]:.3f} across {max_const_run} samples.")
            steps = [
                "Check transmitter register freeze or 4–20 mA signal loop.",
                "Compare with handheld calibrated reference meter before diagnosing HVAC hardware.",
            ]
            conf = 0.84
        elif range_bad > 0:
            sensor_status = "faulty"
            eq_status = "unknown"
            classification = "faulty_sensor"
            issue = f"Unrealistic physical value(s) outside [{thresh.min_valid}, {thresh.max_valid}] {thresh.expected_unit}."  # type: ignore[union-attr]
            evidence.append(f"{range_bad} reading(s) exceed configured physical bounds for '{stype}'.")
            if corroborated_abnormal_count <= 1:
                evidence.append("Paired sensors on the same equipment did not exhibit corresponding physical shifts.")
            steps = [
                "Inspect sensor probe calibration, open/shorted thermocouple/RTD wiring, and scaling factors.",
            ]
            conf = 0.88
        elif sensor_anomaly_flags.get(sname):
            if corroborated_abnormal_count >= 2:
                sensor_status = "healthy"
                eq_status = "suspected_malfunction"
                classification = "genuine_equipment_malfunction"
                issue = "Corroborated multi-sensor deviation consistent with physical equipment abnormality."
                evidence.append(
                    f"'{sname}' deviation is corroborated by {corroborated_abnormal_count} sensors changing together."
                )
                steps = [
                    "Trigger AI Failure Investigation Agent and inspect physical HVAC component.",
                ]
                conf = 0.79
            else:
                sensor_status = "unverified"
                eq_status = "transient_operating_change"
                classification = "temporary_operating_condition_change"
                issue = "Isolated transient reading shift without multi-sensor fault corroboration."
                evidence.append("Deviation occurred on a single channel while paired sensors remained stable.")
                steps = [
                    "Check scheduled setpoint changes or economizer mode transitions before escalating.",
                ]
                conf = 0.65
        else:
            # Check for moderate drift or healthy state
            sensor_status = "healthy"
            eq_status = "normal"
            classification = "unknown_or_insufficient_evidence" if (latest_q and latest_q.overall_score < 60) else "genuine_equipment_malfunction"
            if classification == "unknown_or_insufficient_evidence":
                issue = "Low overall dataset trust score prevents confident sensor vs equipment separation."
                evidence.append(f"Module 04 Trust Score is {latest_q.overall_score}/100.")  # type: ignore[union-attr]
                steps = ["Inspect Module 04 Quality Warnings and collect fresh telemetry."]
                conf = 0.45
            else:
                classification = "temporary_operating_condition_change" if max_gap_sec > gap_limit else "genuine_equipment_malfunction"
                # Nominal healthy case: report healthy sensor and normal equipment explicitly
                if max_gap_sec <= gap_limit:
                    classification = "temporary_operating_condition_change"
                    eq_status = "normal"
                    issue = "No sensor fault or abnormal equipment signature detected; normal operation."
                    evidence.append("All readings within physical bounds, normal sampling cadence, and stable baseline.")
                    steps = ["Continue routine monitoring."]
                    conf = 0.90
                else:
                    eq_status = "normal"
                    issue = f"Minor polling irregularity ({int(max_gap_sec)}s); readings otherwise normal."
                    evidence.append("No frozen, out-of-range, or correlated fault patterns found.")
                    steps = ["Verify BMS polling interval stability."]
                    conf = 0.75

        rec = SensorDiagnosticAssessment(
            equipment_id=eq.id,
            upload_id=upload.id,
            sensor_name=sname,
            sensor_type=stype,
            sensor_status=sensor_status,
            equipment_status=eq_status,
            failure_classification=classification,
            detected_issue=issue,
            supporting_evidence=evidence,
            diagnostic_confidence=round(conf, 3),
            recommended_verification_steps=steps,
            sensor_fault_disclaimer=(
                "Sensor diagnostics separate measurement/communication anomalies from physical HVAC faults. "
                "A faulty or disconnected sensor is NEVER automatically classified as an equipment failure."
            ),
            created_by=user_id,
        )
        db.add(rec)
        assessments.append(rec)

    db.commit()
    for a in assessments:
        db.refresh(a)
    return assessments
