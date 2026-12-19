from datetime import datetime, timezone
from typing import Any, Optional

import joblib
import numpy as np
import pandas as pd
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ml.train_baseline import train_and_register_baseline_models
from app.models.classification import FaultInvestigationCase
from app.models.fault_detection import (
    AnomalyDetectionRecord,
    FaultDetectionRun,
    MLModelRegistry,
)
from app.schemas.classification import (
    RunOpenSetClassificationRequest,
    TechnicianConfirmFaultRequest,
)
from app.services.fault_detection_service import get_detection_run_or_404


def _compute_centroid_distance(
    row_dict: dict[str, float],
    predicted_class: str,
    open_set_stats: dict[str, Any],
    feature_names: list[str],
    medians: dict[str, float],
) -> tuple[Optional[float], Optional[float]]:
    centroids = open_set_stats.get("centroids", {})
    radii = open_set_stats.get("p95_radii", {})
    means = open_set_stats.get("feature_means", {})
    stds = open_set_stats.get("feature_stds", {})

    if predicted_class not in centroids:
        return None, None

    vec = []
    for f in feature_names:
        val = row_dict.get(f, medians.get(f, 0.0))
        mu = means.get(f, 0.0)
        sd = stds.get(f, 1.0) or 1.0
        vec.append((val - mu) / sd)

    dist = float(np.linalg.norm(np.array(vec) - np.array(centroids[predicted_class])))
    p95 = float(radii.get(predicted_class, 3.0))
    return round(dist, 4), round(p95, 4)


def _extract_supporting_evidence(
    row_dict: dict[str, float],
    open_set_stats: dict[str, Any],
    feature_names: list[str],
) -> list[dict[str, Any]]:
    means = open_set_stats.get("feature_means", {})
    stds = open_set_stats.get("feature_stds", {})
    evidence: list[dict[str, Any]] = []
    for f in feature_names:
        if f not in row_dict:
            continue
        val = row_dict[f]
        mu = means.get(f, val)
        sd = stds.get(f, 1.0) or 1.0
        z = (val - mu) / sd
        if abs(z) >= 1.0:
            evidence.append(
                {
                    "sensor_feature": f,
                    "observed_value": round(val, 3),
                    "reference_mean": round(mu, 3),
                    "z_deviation": round(z, 2),
                    "direction": "elevated" if z > 0 else "depressed",
                }
            )
    evidence.sort(key=lambda e: abs(e["z_deviation"]), reverse=True)
    return evidence[:6]


def run_open_set_classification(
    db: Session,
    payload: RunOpenSetClassificationRequest,
) -> list[FaultInvestigationCase]:
    train_and_register_baseline_models(db)
    det_run = get_detection_run_or_404(db, payload.detection_run_id)

    clf_model_rec = (
        db.get(MLModelRegistry, det_run.classifier_model_id)
        if det_run.classifier_model_id
        else db.scalar(
            select(MLModelRegistry)
            .where(
                MLModelRegistry.task_type == "fault_classification",
                MLModelRegistry.is_active.is_(True),
            )
            .order_by(MLModelRegistry.trained_at.desc())
            .limit(1)
        )
    )
    if not clf_model_rec:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No trained fault classification model found in registry.",
        )

    bundle = joblib.load(clf_model_rec.artifact_path)
    clf_model = bundle["model"]
    le = bundle["label_encoder"]
    feature_names: list[str] = bundle["feature_names"]
    medians: dict[str, float] = bundle["feature_medians"]
    open_set_stats: dict[str, Any] = bundle.get("open_set_stats", {})

    candidate_records = [
        r
        for r in det_run.anomalies
        if payload.include_normal_records
        or r.is_anomaly
        or (r.classifier_prediction and r.classifier_prediction != "normal")
    ]

    if not candidate_records:
        # If no abnormal records exist, evaluate the latest reading so technician sees explicit 'normal'
        if det_run.anomalies:
            candidate_records = [det_run.anomalies[-1]]
        else:
            return []

    created_cases: list[FaultInvestigationCase] = []
    for rec in candidate_records:
        # Map supporting_readings back to canonical feature_names when needed
        row_features: dict[str, float] = {}
        # Load raw SensorReading types by matching sensor_name or canonical keys
        for fname in feature_names:
            if fname in rec.supporting_readings:
                row_features[fname] = float(rec.supporting_readings[fname])
            else:
                # Fallback heuristic from common column names
                matched_val = None
                for k, v in rec.supporting_readings.items():
                    kl = k.lower()
                    if (
                        (fname == "temperature" and "temp" in kl)
                        or (fname == "humidity" and ("humid" in kl or "rh" in kl))
                        or (fname == "pressure" and "press" in kl)
                        or (fname == "airflow" and ("flow" in kl or "cfm" in kl))
                        or (fname == "vibration" and "vibr" in kl)
                        or (fname == "fan_speed" and ("speed" in kl or "rpm" in kl))
                        or (fname == "valve_position" and ("valve" in kl or "damper" in kl))
                        or (fname == "energy_consumption" and ("power" in kl or "kw" in kl or "energy" in kl))
                    ):
                        matched_val = float(v)
                        break
                row_features[fname] = matched_val if matched_val is not None else float(medians.get(fname, 0.0))

        X_row = pd.DataFrame([row_features])[feature_names]
        proba_vec = clf_model.predict_proba(X_row)[0]
        classes = [str(c) for c in le.classes_]
        prob_map = {cls: round(float(p), 4) for cls, p in zip(classes, proba_vec)}

        best_idx = int(np.argmax(proba_vec))
        top_class = classes[best_idx]
        top_conf = float(proba_vec[best_idx])

        dist, p95_radius = _compute_centroid_distance(
            row_features, top_class, open_set_stats, feature_names, medians
        )

        # Open-set novelty gating: low confidence OR out-of-distribution centroid distance
        is_unknown = False
        reasons: list[str] = []
        if top_conf < payload.confidence_threshold:
            is_unknown = True
            reasons.append(
                f"Classifier confidence {top_conf:.2f} is below threshold {payload.confidence_threshold:.2f}."
            )
        if dist is not None and p95_radius is not None and dist > p95_radius * payload.distance_multiplier:
            is_unknown = True
            reasons.append(
                f"Feature distance ({dist:.2f}) exceeds known-class '{top_class}' envelope "
                f"({p95_radius * payload.distance_multiplier:.2f})."
            )
        # Also catch Isolation Forest severe anomalies where classifier still says 'normal' with low/moderate certainty
        if rec.is_anomaly and top_class == "normal":
            is_unknown = True
            reasons.append(
                "Isolation Forest flagged an out-of-baseline anomaly while supervised classifier predicted 'normal'; "
                "pattern does not confidently match trained fault classes."
            )

        final_prediction = "unknown_requires_investigation" if is_unknown else top_class
        evidence = _extract_supporting_evidence(row_features, open_set_stats, feature_names)

        limitations = [
            "Open-set gating detects unfamiliar patterns via confidence and centroid-distance thresholds; it is NOT zero-shot fault recognition.",
            f"Classifier trained only on known classes: {', '.join(classes)}.",
            "Predicted fault category is a decision-support hypothesis and must be verified by a technician before recording a confirmed fault.",
        ]
        if rec.missing_features_imputed:
            limitations.append(
                f"Missing sensor features were median-imputed ({', '.join(rec.missing_features_imputed)}), reducing classification certainty."
            )

        case = FaultInvestigationCase(
            detection_run_id=det_run.id,
            anomaly_record_id=rec.id,
            equipment_id=det_run.equipment_id,
            model_id=clf_model_rec.id,
            timestamp=rec.timestamp,
            predicted_fault_category=final_prediction,
            is_open_set_unknown=is_unknown,
            open_set_reason="; ".join(reasons) if reasons else None,
            confidence_score=round(top_conf, 4),
            distance_to_known_centroid=dist,
            class_probabilities=prob_map,
            supporting_evidence=evidence,
            model_limitations=limitations,
            sensor_snapshot=rec.supporting_readings,
            investigation_status="pending_review",
        )
        db.add(case)
        created_cases.append(case)

    db.commit()
    for c in created_cases:
        db.refresh(c)
    return created_cases


def technician_confirm_case(
    db: Session,
    case_id: int,
    payload: TechnicianConfirmFaultRequest,
    user_id: int,
) -> FaultInvestigationCase:
    case = db.get(FaultInvestigationCase, case_id)
    if not case:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fault investigation case not found.",
        )

    case.technician_confirmed_fault = payload.technician_confirmed_fault.strip()
    case.investigation_status = payload.investigation_status
    case.technician_notes = payload.technician_notes
    case.confirmed_by = user_id
    case.confirmed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(case)
    return case
