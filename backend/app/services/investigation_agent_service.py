from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.copilot import TechnicalDocument
from app.models.equipment import Equipment
from app.models.fault_detection import FaultDetectionRun
from app.models.ingestion import SensorReading
from app.models.investigation_agent import FailureInvestigationReport
from app.models.quality import QualityReport, QualityThreshold
from app.schemas.investigation_agent import (
    FailureInvestigationReportOut,
    RunInvestigationAgentRequest,
)
from app.services import gemini_service, governance_service, health_history_service
from app.services.fault_detection_service import get_detection_run_or_404


EXPECTED_HVAC_SENSORS = [
    "temperature",
    "humidity",
    "pressure",
    "airflow",
    "vibration",
    "fan_speed",
    "valve_position",
    "energy_consumption",
]


def _extract_canonical(readings: dict[str, Any]) -> dict[str, float]:
    out: dict[str, float] = {}
    for k, v in readings.items():
        if v is None:
            continue
        try:
            val = float(v)
        except (TypeError, ValueError):
            continue
        kl = k.lower()
        if "temp" in kl:
            out["temperature"] = val
        elif "humid" in kl or "rh" in kl:
            out["humidity"] = val
        elif "press" in kl:
            out["pressure"] = val
        elif "flow" in kl or "cfm" in kl:
            out["airflow"] = val
        elif "vibr" in kl:
            out["vibration"] = val
        elif "speed" in kl or "rpm" in kl:
            out["fan_speed"] = val
        elif "valve" in kl or "damper" in kl:
            out["valve_position"] = val
        elif "power" in kl or "kw" in kl or "energy" in kl:
            out["energy_consumption"] = val
    return out


def run_investigation_agent(
    db: Session,
    payload: RunInvestigationAgentRequest,
    user_id: int,
) -> FailureInvestigationReportOut:
    eq = db.scalar(
        select(Equipment)
        .options(joinedload(Equipment.components), joinedload(Equipment.maintenance_records))
        .where(Equipment.id == payload.equipment_id)
    )
    if not eq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    det_run: Optional[FaultDetectionRun] = (
        get_detection_run_or_404(db, payload.detection_run_id)
        if payload.detection_run_id
        else db.scalar(
            select(FaultDetectionRun)
            .options(joinedload(FaultDetectionRun.anomalies))
            .where(FaultDetectionRun.equipment_id == eq.id)
            .order_by(FaultDetectionRun.created_at.desc())
            .limit(1)
        )
    )

    if not det_run or not det_run.anomalies:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fault detection run with sensor anomalies/readings found for this equipment. Run Fault Detection first.",
        )

    # Identify worst abnormal record or latest record
    abnormal_list = [
        a for a in det_run.anomalies if a.is_anomaly or (a.classifier_prediction and a.classifier_prediction != "normal")
    ]
    focus_rec = max(abnormal_list, key=lambda a: a.anomaly_score) if abnormal_list else det_run.anomalies[-1]
    abnormal_readings = focus_rec.supporting_readings
    canonical = _extract_canonical(abnormal_readings)

    # Historical operating conditions from recent valid sensor readings
    recent_rows = list(
        db.scalars(
            select(SensorReading)
            .where(
                SensorReading.equipment_id == eq.id,
                SensorReading.is_valid.is_(True),
                SensorReading.numeric_value.is_not(None),
            )
            .order_by(SensorReading.timestamp.desc())
            .limit(200)
        ).all()
    )
    hist_stats: dict[str, Any] = {}
    by_type: dict[str, list[float]] = {}
    for r in recent_rows:
        by_type.setdefault(r.sensor_type, []).append(float(r.numeric_value))  # type: ignore[arg-type]
    for st, vals in by_type.items():
        hist_stats[st] = {
            "mean": round(sum(vals) / len(vals), 2),
            "min": round(min(vals), 2),
            "max": round(max(vals), 2),
            "samples": len(vals),
        }

    # Check operating limits (QualityThreshold) and equipment specs
    thresholds = list(
        db.scalars(
            select(QualityThreshold).where(
                (QualityThreshold.equipment_id == eq.id) | (QualityThreshold.equipment_id.is_(None))
            )
        ).all()
    )
    limits_map = {t.sensor_type: f"[{t.min_valid}, {t.max_valid}] {t.expected_unit}" for t in thresholds}

    # Retrieve failure memory & historical patterns (Module 5)
    history = health_history_service.retrieve_relevant_history(db, eq.id)
    historical_incidents = [
        {"title": ev.title, "certainty": ev.certainty_status, "timestamp": ev.timestamp, "summary": ev.summary}
        for ev in history.timeline[:6]
    ]
    confirmed_patterns = {p.pattern_key: p for p in history.recurring_patterns if p.confirmed_count > 0}

    # Retrieve approved maintenance documents
    docs = list(db.scalars(select(TechnicalDocument).where(TechnicalDocument.is_approved.is_(True))).all())
    doc_by_topic = {d.fault_topic: d for d in docs}

    # Missing evidence check
    missing_evidence: list[str] = []
    present_types = set(canonical.keys())
    for expected in EXPECTED_HVAC_SENSORS:
        if expected not in present_types:
            missing_evidence.append(f"Missing '{expected}' sensor reading in current telemetry snapshot.")
    if focus_rec.missing_features_imputed:
        missing_evidence.append(
            f"ML detection model had to median-impute missing features: {', '.join(focus_rec.missing_features_imputed)}."
        )
    latest_q = db.scalar(
        select(QualityReport).where(QualityReport.equipment_id == eq.id).order_by(QualityReport.analyzed_at.desc()).limit(1)
    )
    if not latest_q:
        missing_evidence.append("No Module 04 Sensor Trust report has been run yet to verify measurement reliability.")

    # Compare multiple possible failure causes with explicit status distinction
    possible_causes: list[dict[str, Any]] = []

    def _add_cause(
        cause_name: str,
        category_status: str,  # confirmed_fault, suspected_fault, unknown_cause
        score: float,
        supporting: list[str],
        contradicting: list[str],
        inspections: list[str],
    ):
        if cause_name in confirmed_patterns:
            supporting.append(
                f"Failure memory shows {confirmed_patterns[cause_name].confirmed_count} prior verified incident(s) of '{cause_name}' on this asset."
            )
            score = min(0.95, score + 0.08)
        doc = doc_by_topic.get(cause_name)
        possible_causes.append(
            {
                "cause_name": cause_name,
                "fault_classification_status": category_status,
                "plausibility_score": round(score, 3),
                "supporting_evidence": supporting,
                "contradicting_evidence": contradicting,
                "recommended_inspections": doc.inspection_steps if doc else inspections,
                "document_reference": f"{doc.doc_code}: {doc.title} ({doc.section_title})" if doc else None,
            }
        )

    # Evaluate physical HVAC signatures
    if canonical.get("pressure", 315) > 360 or canonical.get("airflow", 18500) < 17000:
        sup = []
        if canonical.get("pressure", 0) > 360:
            sup.append(f"Static pressure elevated at {canonical['pressure']} Pa (baseline ~315 Pa).")
        if canonical.get("airflow", 99999) < 17000:
            sup.append(f"Airflow depressed at {canonical['airflow']} CFM.")
        if canonical.get("energy_consumption", 0) > 16.5:
            sup.append(f"Fan power elevated at {canonical['energy_consumption']} kW.")
        _add_cause(
            "filter_restriction",
            "suspected_fault",
            0.78 if len(sup) >= 2 else 0.55,
            sup,
            [],
            ["Measure differential pressure (ΔP) across filter media bank.", "Visually inspect filter loading."],
        )

    if canonical.get("vibration", 1.4) > 2.5 or canonical.get("fan_speed", 1200) < 1120:
        sup = []
        if canonical.get("vibration", 0) > 2.5:
            sup.append(f"Fan vibration elevated at {canonical['vibration']} mm/s.")
        if canonical.get("fan_speed", 9999) < 1120:
            sup.append(f"Fan speed reduced to {canonical['fan_speed']} RPM.")
        _add_cause(
            "fan_degradation",
            "suspected_fault",
            0.75 if len(sup) >= 2 else 0.52,
            sup,
            [],
            ["Inspect fan belt tension, sheave alignment, and bearing temperature."],
        )

    if canonical.get("temperature", 13.5) > 15.8 or canonical.get("valve_position", 55) > 82:
        sup = []
        if canonical.get("temperature", 0) > 15.8:
            sup.append(f"Supply air temperature elevated at {canonical['temperature']} °C.")
        if canonical.get("valve_position", 0) > 82:
            sup.append(f"CHW valve command saturated at {canonical['valve_position']}%.")
        _add_cause(
            "coil_performance_issue",
            "suspected_fault",
            0.68,
            sup,
            [],
            ["Measure CHW supply/return ΔT and inspect cooling coil fins for fouling."],
        )

    if canonical.get("temperature", 13.5) > 35.0 or canonical.get("temperature", 13.5) < 0.0:
        _add_cause(
            "sensor_malfunction",
            "suspected_fault",
            0.84,
            [f"Physically implausible temperature reading ({canonical['temperature']} °C) suggests sensor/wiring error."],
            [],
            ["Verify duct temperature probe against a calibrated handheld reference."],
        )

    if not possible_causes or (focus_rec.is_anomaly and focus_rec.classifier_prediction == "unknown_requires_investigation"):
        _add_cause(
            "unknown_cause",
            "unknown_cause",
            0.45,
            [f"Anomaly score {focus_rec.anomaly_score:.2f} observed without a clear single physical fault match."],
            ["Insufficient multi-sensor agreement for high-confidence fault isolation."],
            ["Perform comprehensive field walkdown and verify sensor calibration before replacing parts."],
        )

    possible_causes.sort(key=lambda c: c["plausibility_score"], reverse=True)

    # Compute investigation confidence based on evidence coverage & data quality
    coverage_ratio = len(present_types) / len(EXPECTED_HVAC_SENSORS)
    quality_factor = (latest_q.overall_score / 100.0) if latest_q else 0.70
    conf_score = round(max(0.15, min(0.95, 0.55 * coverage_ratio + 0.45 * quality_factor)), 3)
    if len(present_types) < 3:
        conf_label = "insufficient"
        rep_status = "insufficient_evidence"
    elif conf_score >= 0.78:
        conf_label = "high"
        rep_status = "completed"
    elif conf_score >= 0.55:
        conf_label = "medium"
        rep_status = "completed"
    else:
        conf_label = "low"
        rep_status = "completed"

    detected_abnormality = (
        f"{det_run.overall_condition} — Anomaly score {focus_rec.anomaly_score:.2f} "
        f"(classifier: {focus_rec.classifier_prediction or 'none'}) at {focus_rec.timestamp.isoformat()}"
    )

    rec_inspections: list[str] = []
    for c in possible_causes[:2]:
        rec_inspections.extend(c["recommended_inspections"])
    rec_inspections = list(dict.fromkeys(rec_inspections))

    next_actions = [
        "Verify sensor readings with Module 04 / Sensor Diagnostics before replacing physical hardware.",
        "Evaluate maintenance trade-offs in What-If Decision Intelligence and Multi-Objective Optimizer.",
        "Have a qualified engineer or technician confirm the root cause on-site before closing the investigation.",
    ]

    hist_conditions = {
        "sensor_baselines": hist_stats,
        "operating_limits": limits_map,
        "specs": eq.specifications or {},
    }

    gemini_res = gemini_service.run_gemini_task(
        "investigation_agent",
        {
            "equipment": {
                "asset_id": eq.asset_id,
                "name": eq.name,
                "category": eq.category,
                "operating_status": eq.operating_status,
            },
            "detected_abnormality": detected_abnormality,
            "abnormal_readings": abnormal_readings,
            "possible_causes": possible_causes,
            "missing_evidence": missing_evidence,
            "historical_incidents": historical_incidents,
            "confidence_label": conf_label,
            "confidence_score": conf_score,
        },
    )
    if gemini_res.get("used_gemini") and isinstance(gemini_res.get("analysis"), dict):
        hist_conditions["gemini_synthesis"] = {
            "provider": gemini_res.get("provider"),
            "model": gemini_res.get("model"),
            **gemini_res["analysis"],
        }
        ai_steps = gemini_res["analysis"].get("recommended_inspection_narrative")
        if isinstance(ai_steps, list) and ai_steps:
            rec_inspections = list(dict.fromkeys([str(s) for s in ai_steps[:4]] + rec_inspections))

    report = FailureInvestigationReport(
        equipment_id=eq.id,
        detection_run_id=det_run.id,
        status=rep_status,
        detected_abnormality=detected_abnormality,
        abnormal_readings=abnormal_readings,
        historical_operating_conditions=hist_conditions,
        possible_causes=possible_causes,
        missing_evidence=missing_evidence,
        historical_incidents_used=historical_incidents,
        investigation_confidence_label=conf_label,
        investigation_confidence_score=conf_score,
        recommended_inspections=rec_inspections,
        suggested_next_actions=next_actions,
        hypothesis_disclaimer=(
            "HYPOTHESIS NOTICE: All causes listed in this report are AI-generated diagnostic hypotheses "
            "('suspected_fault' or 'unknown_cause'), NOT confirmed equipment failures. Physical inspection is required for confirmation."
        ),
        created_by=user_id,
    )
    db.add(report)
    governance_service.create_notification(
        db,
        category="investigation_report",
        severity="warning" if conf_label in {"medium", "high"} else "info",
        title=f"AI Failure Investigation Report — {eq.asset_id}",
        message=f"Top suspected cause: {possible_causes[0]['cause_name']} (confidence: {conf_label}).",
        equipment_id=eq.id,
        link_path="/investigation-agent",
    )
    governance_service.record_audit_log(
        db,
        module="investigation_agent",
        action="generate_investigation_report",
        entity_type="failure_investigation_report",
        entity_id=eq.asset_id,
        actor_user_id=user_id,
        details={"confidence": conf_label, "top_cause": possible_causes[0]["cause_name"]},
    )
    db.commit()
    db.refresh(report)

    return _to_out(report, eq)


def _to_out(report: FailureInvestigationReport, eq: Optional[Equipment]) -> FailureInvestigationReportOut:
    return FailureInvestigationReportOut(
        id=report.id,
        equipment_id=report.equipment_id,
        equipment_name=eq.name if eq else None,
        asset_id=eq.asset_id if eq else None,
        detection_run_id=report.detection_run_id,
        status=report.status,
        detected_abnormality=report.detected_abnormality,
        abnormal_readings=report.abnormal_readings,
        historical_operating_conditions=report.historical_operating_conditions,
        possible_causes=report.possible_causes,
        missing_evidence=report.missing_evidence,
        historical_incidents_used=report.historical_incidents_used,
        investigation_confidence_label=report.investigation_confidence_label,
        investigation_confidence_score=report.investigation_confidence_score,
        recommended_inspections=report.recommended_inspections,
        suggested_next_actions=report.suggested_next_actions,
        hypothesis_disclaimer=report.hypothesis_disclaimer,
        created_at=report.created_at,
    )
