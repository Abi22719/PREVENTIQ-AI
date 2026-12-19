from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.bayesian import (
    BayesianDiagnosisSession,
    BayesianEvidenceUpdate,
    BayesianNetworkConfig,
)
from app.models.equipment import Equipment
from app.models.fault_detection import FaultDetectionRun
from app.schemas.bayesian import (
    AddBayesianEvidenceRequest,
    StartBayesianSessionRequest,
    UpdateBayesianPriorsRequest,
)
from app.services.fault_detection_service import get_detection_run_or_404


DEFAULT_HVAC_BAYESIAN_NETWORK: dict[str, Any] = {
    "name": "AHU-Fault-Diagnosis-BN-v1",
    "version": "1.0.0",
    "description": (
        "Transparent Naive/Discrete Bayesian Network mapping discretized HVAC sensor observations "
        "and technician inspection findings to relative likelihoods across 7 AHU fault hypotheses."
    ),
    "fault_categories": [
        "normal_operation",
        "filter_restriction",
        "fan_degradation",
        "stuck_damper",
        "valve_malfunction",
        "coil_performance_issue",
        "sensor_malfunction",
    ],
    "priors": {
        "normal_operation": 0.40,
        "filter_restriction": 0.16,
        "fan_degradation": 0.10,
        "stuck_damper": 0.08,
        "valve_malfunction": 0.09,
        "coil_performance_issue": 0.09,
        "sensor_malfunction": 0.08,
    },
    "prior_source_note": (
        "Documented engineering assumptions for an abnormal investigation context (ASHRAE AHU maintenance prevalence baseline). "
        "These priors are starting weights, NOT calibrated site failure probabilities."
    ),
    # P(evidence_state | hypothesis)
    "likelihood_tables": {
        "static_pressure": {
            "high": {
                "normal_operation": 0.05,
                "filter_restriction": 0.85,
                "fan_degradation": 0.15,
                "stuck_damper": 0.10,
                "valve_malfunction": 0.10,
                "coil_performance_issue": 0.25,
                "sensor_malfunction": 0.20,
            },
            "low": {
                "normal_operation": 0.05,
                "filter_restriction": 0.05,
                "fan_degradation": 0.45,
                "stuck_damper": 0.78,
                "valve_malfunction": 0.10,
                "coil_performance_issue": 0.10,
                "sensor_malfunction": 0.20,
            },
            "normal": {
                "normal_operation": 0.90,
                "filter_restriction": 0.10,
                "fan_degradation": 0.40,
                "stuck_damper": 0.12,
                "valve_malfunction": 0.80,
                "coil_performance_issue": 0.65,
                "sensor_malfunction": 0.60,
            },
        },
        "airflow": {
            "low": {
                "normal_operation": 0.05,
                "filter_restriction": 0.80,
                "fan_degradation": 0.72,
                "stuck_damper": 0.88,
                "valve_malfunction": 0.10,
                "coil_performance_issue": 0.25,
                "sensor_malfunction": 0.20,
            },
            "normal": {
                "normal_operation": 0.90,
                "filter_restriction": 0.15,
                "fan_degradation": 0.20,
                "stuck_damper": 0.08,
                "valve_malfunction": 0.85,
                "coil_performance_issue": 0.70,
                "sensor_malfunction": 0.65,
            },
            "high": {
                "normal_operation": 0.05,
                "filter_restriction": 0.05,
                "fan_degradation": 0.08,
                "stuck_damper": 0.04,
                "valve_malfunction": 0.05,
                "coil_performance_issue": 0.05,
                "sensor_malfunction": 0.15,
            },
        },
        "vibration": {
            "high": {
                "normal_operation": 0.04,
                "filter_restriction": 0.18,
                "fan_degradation": 0.88,
                "stuck_damper": 0.12,
                "valve_malfunction": 0.05,
                "coil_performance_issue": 0.08,
                "sensor_malfunction": 0.15,
            },
            "normal": {
                "normal_operation": 0.96,
                "filter_restriction": 0.82,
                "fan_degradation": 0.12,
                "stuck_damper": 0.88,
                "valve_malfunction": 0.95,
                "coil_performance_issue": 0.92,
                "sensor_malfunction": 0.85,
            },
        },
        "supply_temperature": {
            "high": {
                "normal_operation": 0.06,
                "filter_restriction": 0.25,
                "fan_degradation": 0.22,
                "stuck_damper": 0.65,
                "valve_malfunction": 0.85,
                "coil_performance_issue": 0.82,
                "sensor_malfunction": 0.35,
            },
            "implausible_spike": {
                "normal_operation": 0.01,
                "filter_restriction": 0.02,
                "fan_degradation": 0.02,
                "stuck_damper": 0.02,
                "valve_malfunction": 0.05,
                "coil_performance_issue": 0.03,
                "sensor_malfunction": 0.90,
            },
            "normal": {
                "normal_operation": 0.93,
                "filter_restriction": 0.73,
                "fan_degradation": 0.76,
                "stuck_damper": 0.33,
                "valve_malfunction": 0.10,
                "coil_performance_issue": 0.15,
                "sensor_malfunction": 0.10,
            },
        },
        "valve_command": {
            "saturated_high": {
                "normal_operation": 0.08,
                "filter_restriction": 0.15,
                "fan_degradation": 0.12,
                "stuck_damper": 0.25,
                "valve_malfunction": 0.82,
                "coil_performance_issue": 0.86,
                "sensor_malfunction": 0.15,
            },
            "normal": {
                "normal_operation": 0.92,
                "filter_restriction": 0.85,
                "fan_degradation": 0.88,
                "stuck_damper": 0.75,
                "valve_malfunction": 0.18,
                "coil_performance_issue": 0.14,
                "sensor_malfunction": 0.85,
            },
        },
        "power_draw": {
            "high": {
                "normal_operation": 0.08,
                "filter_restriction": 0.75,
                "fan_degradation": 0.70,
                "stuck_damper": 0.35,
                "valve_malfunction": 0.25,
                "coil_performance_issue": 0.45,
                "sensor_malfunction": 0.10,
            },
            "normal": {
                "normal_operation": 0.92,
                "filter_restriction": 0.25,
                "fan_degradation": 0.30,
                "stuck_damper": 0.65,
                "valve_malfunction": 0.75,
                "coil_performance_issue": 0.55,
                "sensor_malfunction": 0.90,
            },
        },
        "tech_filter_inspection": {
            "dirty_clogged": {
                "normal_operation": 0.03,
                "filter_restriction": 0.94,
                "fan_degradation": 0.10,
                "stuck_damper": 0.05,
                "valve_malfunction": 0.03,
                "coil_performance_issue": 0.08,
                "sensor_malfunction": 0.03,
            },
            "clean": {
                "normal_operation": 0.85,
                "filter_restriction": 0.04,
                "fan_degradation": 0.75,
                "stuck_damper": 0.75,
                "valve_malfunction": 0.80,
                "coil_performance_issue": 0.75,
                "sensor_malfunction": 0.80,
            },
        },
        "tech_damper_check": {
            "stuck_or_disconnected": {
                "normal_operation": 0.02,
                "filter_restriction": 0.04,
                "fan_degradation": 0.04,
                "stuck_damper": 0.95,
                "valve_malfunction": 0.03,
                "coil_performance_issue": 0.03,
                "sensor_malfunction": 0.04,
            },
            "moves_freely": {
                "normal_operation": 0.90,
                "filter_restriction": 0.85,
                "fan_degradation": 0.85,
                "stuck_damper": 0.04,
                "valve_malfunction": 0.85,
                "coil_performance_issue": 0.85,
                "sensor_malfunction": 0.85,
            },
        },
        "tech_belt_bearing_check": {
            "worn_or_loose": {
                "normal_operation": 0.03,
                "filter_restriction": 0.05,
                "fan_degradation": 0.93,
                "stuck_damper": 0.04,
                "valve_malfunction": 0.03,
                "coil_performance_issue": 0.03,
                "sensor_malfunction": 0.04,
            },
            "healthy": {
                "normal_operation": 0.90,
                "filter_restriction": 0.85,
                "fan_degradation": 0.06,
                "stuck_damper": 0.85,
                "valve_malfunction": 0.85,
                "coil_performance_issue": 0.85,
                "sensor_malfunction": 0.85,
            },
        },
    },
}


def ensure_default_bayesian_network(db: Session) -> BayesianNetworkConfig:
    existing = db.scalar(
        select(BayesianNetworkConfig).where(
            BayesianNetworkConfig.name == DEFAULT_HVAC_BAYESIAN_NETWORK["name"]
        )
    )
    if existing:
        return existing
    cfg = BayesianNetworkConfig(**DEFAULT_HVAC_BAYESIAN_NETWORK)
    db.add(cfg)
    db.commit()
    db.refresh(cfg)
    return cfg


def update_network_priors(
    db: Session,
    network_id: int,
    payload: UpdateBayesianPriorsRequest,
) -> BayesianNetworkConfig:
    cfg = db.get(BayesianNetworkConfig, network_id)
    if not cfg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bayesian network not found.")

    total = sum(max(0.0, float(v)) for v in payload.priors.values())
    if total <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Prior weights must sum to > 0.")

    normalized = {
        cat: round(max(0.0001, float(payload.priors.get(cat, 0.01))) / total, 4)
        for cat in cfg.fault_categories
    }
    # Renormalize cleanly to 1.0
    norm_sum = sum(normalized.values())
    cfg.priors = {k: round(v / norm_sum, 4) for k, v in normalized.items()}
    cfg.prior_source_note = payload.prior_source_note
    db.commit()
    db.refresh(cfg)
    return cfg


def _discretize_readings_to_evidence(readings: dict[str, Any]) -> tuple[dict[str, str], list[str]]:
    ev: dict[str, str] = {}
    missing: list[str] = []

    def _find_val(*substrs: str) -> Optional[float]:
        for k, v in readings.items():
            if v is None:
                continue
            kl = k.lower()
            if any(s in kl for s in substrs):
                try:
                    return float(v)
                except (TypeError, ValueError):
                    return None
        return None

    press = _find_val("press")
    if press is None:
        missing.append("static_pressure (no pressure reading available; skipped in update)")
    elif press > 360:
        ev["static_pressure"] = "high"
    elif press < 290:
        ev["static_pressure"] = "low"
    else:
        ev["static_pressure"] = "normal"

    flow = _find_val("flow", "cfm")
    if flow is None:
        missing.append("airflow (no airflow reading available; skipped in update)")
    elif flow < 17000:
        ev["airflow"] = "low"
    elif flow > 21500:
        ev["airflow"] = "high"
    else:
        ev["airflow"] = "normal"

    vib = _find_val("vibr")
    if vib is None:
        missing.append("vibration (no vibration reading available; skipped in update)")
    elif vib > 2.8:
        ev["vibration"] = "high"
    else:
        ev["vibration"] = "normal"

    temp = _find_val("temp")
    if temp is None:
        missing.append("supply_temperature (no temperature reading available; skipped in update)")
    elif temp > 30.0 or temp < 0.0:
        ev["supply_temperature"] = "implausible_spike"
    elif temp > 15.8:
        ev["supply_temperature"] = "high"
    else:
        ev["supply_temperature"] = "normal"

    valve = _find_val("valve", "damper")
    if valve is None:
        missing.append("valve_command (no valve/damper position reading available; skipped)")
    elif valve > 80.0:
        ev["valve_command"] = "saturated_high"
    else:
        ev["valve_command"] = "normal"

    power = _find_val("power", "kw", "energy")
    if power is None:
        missing.append("power_draw (no power/energy reading available; skipped)")
    elif power > 16.8:
        ev["power_draw"] = "high"
    else:
        ev["power_draw"] = "normal"

    return ev, missing


def _apply_bayes_update(
    prior_dist: dict[str, float],
    evidence_items: dict[str, str],
    likelihood_tables: dict[str, Any],
) -> tuple[dict[str, float], list[dict[str, Any]], list[str], list[str]]:
    unnormalized = dict(prior_dist)
    drivers_per_hyp: dict[str, list[str]] = {h: [] for h in prior_dist}
    ignored_missing: list[str] = []
    conflicts: list[str] = []

    favored_by_evidence: dict[str, str] = {}

    for ev_key, ev_state in evidence_items.items():
        cpt = likelihood_tables.get(ev_key)
        if not cpt or ev_state not in cpt:
            ignored_missing.append(f"Observation '{ev_key}={ev_state}' has no CPT entry and was ignored safely.")
            continue
        state_probs = cpt[ev_state]
        best_h = max(state_probs.items(), key=lambda kv: kv[1])[0]
        favored_by_evidence[f"{ev_key}={ev_state}"] = best_h

        avg_l = sum(float(state_probs.get(h, 0.1)) for h in prior_dist) / max(len(prior_dist), 1)
        for h in prior_dist:
            lk = max(1e-4, float(state_probs.get(h, 0.1)))
            unnormalized[h] *= lk
            ratio = lk / max(avg_l, 1e-4)
            if ratio >= 1.35:
                drivers_per_hyp[h].append(f"+ {ev_key}={ev_state} (likelihood {lk:.2f}, boosts hypothesis)")
            elif ratio <= 0.65:
                drivers_per_hyp[h].append(f"- {ev_key}={ev_state} (likelihood {lk:.2f}, weakens hypothesis)")

    # Detect conflicting evidence: non-normal pieces of evidence pointing to different fault hypotheses
    fault_targets = {k: v for k, v in favored_by_evidence.items() if v != "normal_operation"}
    distinct_faults = set(fault_targets.values())
    if len(distinct_faults) >= 2:
        conflicts.append(
            "Conflicting/competing evidence detected: "
            + "; ".join(f"{ev} favors '{h}'" for ev, h in fault_targets.items())
            + "."
        )

    total = sum(unnormalized.values()) or 1.0
    posterior = {h: round(v / total, 4) for h, v in unnormalized.items()}

    explanations = []
    for h in sorted(posterior.keys(), key=lambda k: posterior[k], reverse=True):
        delta = round(posterior[h] - prior_dist[h], 4)
        direction = "increased" if delta > 0.005 else ("decreased" if delta < -0.005 else "unchanged")
        explanations.append(
            {
                "hypothesis": h,
                "prior": round(prior_dist[h], 4),
                "posterior": posterior[h],
                "delta": delta,
                "trend": direction,
                "reasons": drivers_per_hyp[h] or ["Evidence was neutral relative to competing hypotheses."],
            }
        )

    return posterior, explanations, conflicts, ignored_missing


def start_bayesian_session(
    db: Session,
    payload: StartBayesianSessionRequest,
    user_id: int,
) -> BayesianDiagnosisSession:
    eq = db.get(Equipment, payload.equipment_id)
    if not eq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    network = (
        db.get(BayesianNetworkConfig, payload.network_id)
        if payload.network_id
        else ensure_default_bayesian_network(db)
    )
    if not network:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bayesian network not found.")

    evidence: dict[str, str] = {}
    missing_notes: list[str] = []

    # Auto-ingest sensor evidence from detection run if provided
    det_run: Optional[FaultDetectionRun] = None
    if payload.detection_run_id is not None:
        det_run = get_detection_run_or_404(db, payload.detection_run_id)
        if det_run.anomalies:
            worst = max(det_run.anomalies, key=lambda a: a.anomaly_score)
            auto_ev, auto_missing = _discretize_readings_to_evidence(worst.supporting_readings)
            evidence.update(auto_ev)
            missing_notes.extend(auto_missing)

    if payload.sensor_evidence:
        evidence.update(payload.sensor_evidence)
    if payload.technician_findings:
        evidence.update(payload.technician_findings)

    priors = {k: float(v) for k, v in network.priors.items()}
    if evidence:
        posteriors, explanations, conflicts, ignored = _apply_bayes_update(
            priors, evidence, network.likelihood_tables
        )
        missing_notes.extend(ignored)
    else:
        posteriors = dict(priors)
        explanations = [
            {
                "hypothesis": h,
                "prior": priors[h],
                "posterior": priors[h],
                "delta": 0.0,
                "trend": "unchanged",
                "reasons": ["No evidence provided yet; showing documented prior baseline."],
            }
            for h in priors
        ]
        conflicts = []
        missing_notes.append("No sensor or technician evidence supplied at initialization.")

    session = BayesianDiagnosisSession(
        equipment_id=eq.id,
        network_id=network.id,
        detection_run_id=det_run.id if det_run else None,
        causal_investigation_id=payload.causal_investigation_id,
        title=payload.title or f"Bayesian Investigation — {eq.asset_id}",
        current_posteriors=posteriors,
        evidence_summary=evidence,
        conflicting_evidence_notes=conflicts,
        missing_evidence_notes=missing_notes,
        calibration_disclaimer=(
            "These scores represent relative hypothesis likelihoods computed from documented priors and conditional "
            "likelihood assumptions. They are NOT empirically calibrated real-world failure probabilities."
        ),
        created_by=user_id,
    )
    db.add(session)
    db.flush()

    db.add(
        BayesianEvidenceUpdate(
            session_id=session.id,
            step_number=1,
            evidence_source="initial_telemetry_and_priors",
            evidence_items=evidence,
            prior_snapshot=priors,
            posterior_snapshot=posteriors,
            hypothesis_explanations=explanations,
            recorded_by=user_id,
        )
    )
    db.commit()
    return get_session_or_404(db, session.id)


def update_bayesian_session(
    db: Session,
    session_id: int,
    payload: AddBayesianEvidenceRequest,
    user_id: int,
) -> BayesianDiagnosisSession:
    session = get_session_or_404(db, session_id)
    network = db.get(BayesianNetworkConfig, session.network_id)
    if not network:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bayesian network config missing.")

    current_prior = {k: float(v) for k, v in session.current_posteriors.items()}
    posteriors, explanations, conflicts, ignored = _apply_bayes_update(
        current_prior, payload.evidence_items, network.likelihood_tables
    )

    merged_ev = dict(session.evidence_summary)
    merged_ev.update(payload.evidence_items)

    session.current_posteriors = posteriors
    session.evidence_summary = merged_ev
    session.conflicting_evidence_notes = list(dict.fromkeys(session.conflicting_evidence_notes + conflicts))
    session.missing_evidence_notes = list(dict.fromkeys(session.missing_evidence_notes + ignored))

    next_step = len(session.updates) + 1
    db.add(
        BayesianEvidenceUpdate(
            session_id=session.id,
            step_number=next_step,
            evidence_source=payload.evidence_source,
            evidence_items=payload.evidence_items,
            prior_snapshot=current_prior,
            posterior_snapshot=posteriors,
            hypothesis_explanations=explanations,
            recorded_by=user_id,
        )
    )
    db.commit()
    return get_session_or_404(db, session.id)


def get_session_or_404(db: Session, session_id: int) -> BayesianDiagnosisSession:
    sess = db.scalar(
        select(BayesianDiagnosisSession)
        .options(joinedload(BayesianDiagnosisSession.updates))
        .where(BayesianDiagnosisSession.id == session_id)
    )
    if not sess:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bayesian diagnosis session not found.")
    sess.updates.sort(key=lambda u: u.step_number)
    return sess
