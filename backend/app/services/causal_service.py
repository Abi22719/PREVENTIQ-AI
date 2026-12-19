from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.causal import (
    CausalEngineeringRule,
    CausalHypothesis,
    CausalInvestigation,
)
from app.models.classification import FaultInvestigationCase
from app.models.equipment import Equipment, EquipmentComponent, MaintenanceRecord
from app.models.fault_detection import FaultDetectionRun
from app.models.quality import QualityReport
from app.schemas.causal import (
    CausalRuleCreateOrUpdate,
    ReviewHypothesisRequest,
    RunCausalInvestigationRequest,
)
from app.services.fault_detection_service import get_detection_run_or_404


DEFAULT_CAUSAL_RULES: list[dict[str, Any]] = [
    {
        "rule_code": "HVAC-FILTER-01",
        "name": "Filter Fouling / Particulate Loading Pathway",
        "target_component_type": "filter",
        "fault_hypothesis_title": "Clogged or restricted air filter bank increasing system resistance",
        "description": "Particulate loading across filter media raises static pressure drop, reduces delivered airflow, and increases fan motor power draw.",
        "rule_conditions": [
            {"sensor": "pressure", "op": ">", "threshold": 360.0, "label": "Elevated static pressure (>360 Pa)"},
            {"sensor": "airflow", "op": "<", "threshold": 17000.0, "label": "Reduced supply airflow (<17,000 CFM)"},
            {"sensor": "energy_consumption", "op": ">", "threshold": 16.5, "label": "Elevated fan power (>16.5 kW)"},
        ],
        "contradicting_conditions": [
            {"sensor": "pressure", "op": "<", "threshold": 290.0, "label": "Low duct static pressure contradicts filter blockage alone"},
        ],
        "distinguishing_measurements": [
            "Measure differential pressure (ΔP) directly across pre-filter and final-filter banks with a calibrated manometer.",
            "Visually inspect filter media loading and check if recent filter replacement was logged.",
        ],
        "assumptions": [
            "Supply fan VFD is operating in duct-static-pressure control or constant-speed mode.",
            "Downstream VAV dampers are not simultaneously fully closed.",
        ],
    },
    {
        "rule_code": "HVAC-FAN-01",
        "name": "Supply Fan Belt / Bearing / Blade Degradation Pathway",
        "target_component_type": "fan",
        "fault_hypothesis_title": "Mechanical fan degradation (bearing wear, imbalance, or belt slip)",
        "description": "Bearing wear or rotor imbalance elevates mechanical vibration while belt slip or fouling lowers effective RPM and airflow.",
        "rule_conditions": [
            {"sensor": "vibration", "op": ">", "threshold": 2.8, "label": "Elevated fan vibration (>2.8 mm/s)"},
            {"sensor": "fan_speed", "op": "<", "threshold": 1120.0, "label": "Depressed effective fan speed (<1120 RPM)"},
            {"sensor": "airflow", "op": "<", "threshold": 17500.0, "label": "Reduced airflow (<17,500 CFM)"},
        ],
        "contradicting_conditions": [
            {"sensor": "vibration", "op": "<", "threshold": 1.8, "label": "Nominal vibration (<1.8 mm/s) argues against severe mechanical imbalance"},
        ],
        "distinguishing_measurements": [
            "Perform triaxial vibration spectrum check (1x RPM imbalance vs bearing defect frequencies).",
            "Inspect drive belt tension, sheave alignment, and VFD frequency command vs actual shaft RPM.",
        ],
        "assumptions": [
            "Vibration accelerometer is mounted securely on fan bearing housing.",
        ],
    },
    {
        "rule_code": "HVAC-DAMPER-01",
        "name": "Stuck or Misaligned Damper Pathway",
        "target_component_type": "damper",
        "fault_hypothesis_title": "Stuck or broken outside/supply air damper linkage",
        "description": "A damper stuck partially closed starves airflow and causes supply temperature and static pressure mismatches.",
        "rule_conditions": [
            {"sensor": "airflow", "op": "<", "threshold": 16500.0, "label": "Severely reduced airflow (<16,500 CFM)"},
            {"sensor": "pressure", "op": "<", "threshold": 295.0, "label": "Low downstream duct static pressure (<295 Pa)"},
            {"sensor": "temperature", "op": ">", "threshold": 15.5, "label": "Elevated supply air temperature (>15.5 °C)"},
        ],
        "contradicting_conditions": [
            {"sensor": "airflow", "op": ">", "threshold": 18200.0, "label": "Healthy airflow (>18,200 CFM) argues against restricted damper"},
        ],
        "distinguishing_measurements": [
            "Compare BMS damper command signal (%) with physical blade position indicator.",
            "Measure mixed-air temperature alongside outdoor and return air temperatures.",
        ],
        "assumptions": [
            "Airflow station is located downstream of the damper section.",
        ],
    },
    {
        "rule_code": "HVAC-VALVE-01",
        "name": "Chilled Water Valve Hunting / Stuck / Leakage Pathway",
        "target_component_type": "valve",
        "fault_hypothesis_title": "Chilled water control valve actuator malfunction or stem binding",
        "description": "Valve failure to modulate properly causes supply air temperature and humidity excursions despite high valve position command.",
        "rule_conditions": [
            {"sensor": "valve_position", "op": ">", "threshold": 75.0, "label": "High valve opening command (>75%)"},
            {"sensor": "temperature", "op": ">", "threshold": 16.0, "label": "Supply air temperature failing to meet cooling setpoint (>16.0 °C)"},
            {"sensor": "humidity", "op": ">", "threshold": 53.0, "label": "Elevated return/supply humidity (>53 %RH)"},
        ],
        "contradicting_conditions": [
            {"sensor": "temperature", "op": "<", "threshold": 14.2, "label": "Supply air temperature well controlled (<14.2 °C)"},
        ],
        "distinguishing_measurements": [
            "Measure chilled water supply and return temperatures (ΔT_CHW) across the cooling coil.",
            "Check physical valve stem travel against BMS actuator feedback.",
        ],
        "assumptions": [
            "Chilled water plant loop is active and providing design differential pressure.",
        ],
    },
    {
        "rule_code": "HVAC-COIL-01",
        "name": "Cooling Coil Fouling / Reduced Heat Transfer Pathway",
        "target_component_type": "coil",
        "fault_hypothesis_title": "Cooling coil air-side fouling or water-side scaling reducing heat transfer",
        "description": "Coil fouling forces the valve near full open while leaving supply air warm and humid and elevating fan/chiller load.",
        "rule_conditions": [
            {"sensor": "valve_position", "op": ">", "threshold": 82.0, "label": "Saturated cooling valve command (>82%)"},
            {"sensor": "temperature", "op": ">", "threshold": 15.8, "label": "Inadequate supply air cooling (>15.8 °C)"},
            {"sensor": "humidity", "op": ">", "threshold": 52.0, "label": "Reduced latent dehumidification (>52 %RH)"},
        ],
        "contradicting_conditions": [
            {"sensor": "valve_position", "op": "<", "threshold": 60.0, "label": "Moderate valve position (<60%) indicates available coil capacity"},
        ],
        "distinguishing_measurements": [
            "Measure air-side ΔP across cooling coil fins and inspect fin surface for biofilm/dust.",
            "Compare leaving water temperature against entering water temperature to separate coil fouling from chilled water plant starvation.",
        ],
        "assumptions": [
            "Chilled water supply temperature is at design setpoint (~6–7 °C).",
        ],
    },
    {
        "rule_code": "HVAC-SENSOR-01",
        "name": "Sensor Calibration Drift / Stuck Transmitter / Faulty Wiring Pathway",
        "target_component_type": "sensor",
        "fault_hypothesis_title": "Sensor instrumentation malfunction or calibration drift (non-mechanical)",
        "description": "Physically implausible spikes, frozen readings, or Module 04 trust warnings indicate telemetry corruption rather than mechanical failure.",
        "rule_conditions": [
            {"sensor": "temperature", "op": ">", "threshold": 30.0, "label": "Physically implausible supply air temperature (>30 °C)"},
        ],
        "contradicting_conditions": [
            {"sensor": "quality_score", "op": ">", "threshold": 90.0, "label": "High Module 04 data quality score (>90) reduces likelihood of gross sensor fault"},
        ],
        "distinguishing_measurements": [
            "Verify reading using an independent calibrated handheld thermohygrometer / pitot tube.",
            "Inspect 4–20 mA / BACnet transducer loop for loose shielding or frozen register values.",
        ],
        "assumptions": [
            "Physical HVAC plant cannot realistically shift supply air above 30 °C instantaneously without heating coil activation.",
        ],
    },
]


def ensure_default_causal_rules(db: Session) -> list[CausalEngineeringRule]:
    existing = {r.rule_code: r for r in db.scalars(select(CausalEngineeringRule)).all()}
    changed = False
    for rule_cfg in DEFAULT_CAUSAL_RULES:
        if rule_cfg["rule_code"] not in existing:
            db.add(CausalEngineeringRule(**rule_cfg))
            changed = True
    if changed:
        db.commit()
    return list(
        db.scalars(select(CausalEngineeringRule).order_by(CausalEngineeringRule.rule_code)).all()
    )


def upsert_causal_rule(
    db: Session,
    payload: CausalRuleCreateOrUpdate,
    user_id: int,
) -> CausalEngineeringRule:
    rule = db.scalar(
        select(CausalEngineeringRule).where(CausalEngineeringRule.rule_code == payload.rule_code)
    )
    if rule:
        for k, v in payload.model_dump().items():
            setattr(rule, k, v)
        rule.created_by = user_id
    else:
        rule = CausalEngineeringRule(**payload.model_dump(), created_by=user_id)
        db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


def _extract_canonical_metrics(readings: dict[str, Any]) -> dict[str, float]:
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
        out[k] = val
    return out


def _eval_condition(metrics: dict[str, float], cond: dict[str, Any]) -> bool:
    sensor = cond.get("sensor")
    op = cond.get("op")
    thresh = cond.get("threshold")
    if sensor not in metrics or thresh is None:
        return False
    val = metrics[sensor]
    if op == ">":
        return val > float(thresh)
    if op == "<":
        return val < float(thresh)
    if op == ">=":
        return val >= float(thresh)
    if op == "<=":
        return val <= float(thresh)
    return False


def run_causal_investigation(
    db: Session,
    payload: RunCausalInvestigationRequest,
    user_id: int,
) -> CausalInvestigation:
    ensure_default_causal_rules(db)
    eq = db.scalar(
        select(Equipment)
        .options(
            joinedload(Equipment.components),
            joinedload(Equipment.maintenance_records),
        )
        .where(Equipment.id == payload.equipment_id)
    )
    if not eq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    det_run: Optional[FaultDetectionRun] = None
    case: Optional[FaultInvestigationCase] = None

    if payload.investigation_case_id is not None:
        case = db.get(FaultInvestigationCase, payload.investigation_case_id)
        if not case:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigation case not found.")
        if case.detection_run_id:
            det_run = get_detection_run_or_404(db, case.detection_run_id)
    elif payload.detection_run_id is not None:
        det_run = get_detection_run_or_404(db, payload.detection_run_id)
    else:
        det_run = db.scalar(
            select(FaultDetectionRun)
            .where(FaultDetectionRun.equipment_id == eq.id)
            .order_by(FaultDetectionRun.created_at.desc())
            .limit(1)
        )

    # Extract target sensor snapshot
    snapshot: dict[str, Any] = {}
    trigger_summary = f"Causal review for {eq.asset_id} ({eq.name})"
    if case is not None:
        snapshot = case.sensor_snapshot
        trigger_summary = f"Case #{case.id}: {case.predicted_fault_category} at {case.timestamp.isoformat()}"
    elif det_run is not None and det_run.anomalies:
        # Pick highest-anomaly-score record
        worst = max(det_run.anomalies, key=lambda a: a.anomaly_score)
        snapshot = worst.supporting_readings
        trigger_summary = f"Detection Run #{det_run.id}: {det_run.anomaly_count} anomalies (peak score {worst.anomaly_score})"

    metrics = _extract_canonical_metrics(snapshot)

    # Incorporate Module 04 data quality context & warnings
    latest_q = db.scalar(
        select(QualityReport)
        .options(joinedload(QualityReport.warnings))
        .where(QualityReport.equipment_id == eq.id)
        .order_by(QualityReport.analyzed_at.desc())
        .limit(1)
    )
    if latest_q:
        metrics["quality_score"] = latest_q.overall_score

    active_rules = list(
        db.scalars(
            select(CausalEngineeringRule).where(CausalEngineeringRule.is_active.is_(True))
        ).all()
    )
    component_types_present = {c.component_type: c for c in eq.components}

    scored_hypotheses: list[dict[str, Any]] = []
    all_assumptions: list[str] = []

    for rule in active_rules:
        supporting: list[str] = []
        contradicting: list[str] = []

        matched_conds = 0
        total_conds = max(len(rule.rule_conditions), 1)
        for cond in rule.rule_conditions:
            if _eval_condition(metrics, cond):
                matched_conds += 1
                supporting.append(str(cond.get("label", cond)))

        for ccond in rule.contradicting_conditions:
            if _eval_condition(metrics, ccond):
                contradicting.append(str(ccond.get("label", ccond)))

        # Equipment structure evidence
        comp = component_types_present.get(rule.target_component_type)
        if comp:
            supporting.append(f"Asset includes tracked component '{comp.name}' (status: {comp.status}).")
            if comp.status in {"warning", "critical"}:
                matched_conds += 0.5
        else:
            contradicting.append(f"No '{rule.target_component_type}' component explicitly registered on asset {eq.asset_id}.")

        # Module 04 quality warning alignment for sensor malfunction vs physical fault
        if rule.target_component_type == "sensor" and latest_q:
            q_warn_types = {w.warning_type for w in latest_q.warnings}
            if q_warn_types.intersection({"stuck_sensor", "suspicious_range", "inconsistent_unit"}):
                matched_conds += 1.0
                supporting.append(
                    f"Module 04 Trust Engine flagged sensor quality issues: {', '.join(sorted(q_warn_types))}."
                )

        # Historical maintenance context
        recent_maint = [
            m for m in eq.maintenance_records
            if rule.target_component_type in (m.title + " " + (m.description or "")).lower()
        ]
        if recent_maint:
            supporting.append(f"Historical maintenance log references {rule.target_component_type}: '{recent_maint[0].title}'.")

        base_score = matched_conds / total_conds
        penalty = 0.18 * len(contradicting)
        plausibility = round(max(0.05, min(0.95, base_score - penalty)), 3)

        pathway = [
            f"Asset Component: {rule.target_component_type.upper()}",
            f"Physical Mechanism: {rule.description}",
            f"Observed Telemetry Alignment: {len(supporting)} supporting vs {len(contradicting)} contradicting signal(s)",
        ]

        all_assumptions.extend(rule.assumptions)
        scored_hypotheses.append(
            {
                "rule_code": rule.rule_code,
                "component_type": rule.target_component_type,
                "hypothesis_title": rule.fault_hypothesis_title,
                "plausibility_score": plausibility,
                "causal_pathway": pathway,
                "supporting_evidence": supporting or ["No direct threshold trigger matched; retained as competing alternative for completeness."],
                "contradicting_evidence": contradicting,
                "distinguishing_measurements": rule.distinguishing_measurements,
                "assumptions": rule.assumptions,
            }
        )

    # Sort descending by plausibility and retain top competing hypotheses (at least top 3)
    scored_hypotheses.sort(key=lambda h: h["plausibility_score"], reverse=True)
    competing = scored_hypotheses[: max(3, min(6, len(scored_hypotheses)))]

    investigation = CausalInvestigation(
        equipment_id=eq.id,
        detection_run_id=det_run.id if det_run else None,
        investigation_case_id=case.id if case else None,
        trigger_summary=trigger_summary,
        rules_evaluated_count=len(active_rules),
        assumptions_applied=list(dict.fromkeys(all_assumptions)),
        non_causal_notice=(
            "These ranked causes are engineering hypotheses derived from rule-based sensor/component relationships. "
            "Correlation or anomaly alignment does NOT prove causation; confirm via physical inspection or distinguishing measurements."
        ),
        created_by=user_id,
    )
    db.add(investigation)
    db.flush()

    for rank, h in enumerate(competing, start=1):
        db.add(
            CausalHypothesis(
                causal_investigation_id=investigation.id,
                rule_code=h["rule_code"],
                component_type=h["component_type"],
                hypothesis_title=h["hypothesis_title"],
                plausibility_score=h["plausibility_score"],
                rank=rank,
                causal_pathway=h["causal_pathway"],
                supporting_evidence=h["supporting_evidence"],
                contradicting_evidence=h["contradicting_evidence"],
                distinguishing_measurements=h["distinguishing_measurements"],
                assumptions=h["assumptions"],
                technician_status="proposed",
            )
        )

    db.commit()
    return get_investigation_or_404(db, investigation.id)


def get_investigation_or_404(db: Session, investigation_id: int) -> CausalInvestigation:
    inv = db.scalar(
        select(CausalInvestigation)
        .options(joinedload(CausalInvestigation.hypotheses))
        .where(CausalInvestigation.id == investigation_id)
    )
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Causal investigation not found.")
    inv.hypotheses.sort(key=lambda h: h.rank)
    return inv


def review_hypothesis(
    db: Session,
    hypothesis_id: int,
    payload: ReviewHypothesisRequest,
    user_id: int,
) -> CausalHypothesis:
    hyp = db.get(CausalHypothesis, hypothesis_id)
    if not hyp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Causal hypothesis not found.")
    hyp.technician_status = payload.technician_status
    hyp.technician_comment = payload.technician_comment
    hyp.reviewed_by = user_id
    hyp.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(hyp)
    return hyp
