from datetime import datetime, timezone
from typing import Any, Optional

import joblib
import numpy as np
import pandas as pd
import shap
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.classification import FaultInvestigationCase
from app.models.explainability import ExplainabilityReport
from app.models.fault_detection import (
    AnomalyDetectionRecord,
    FaultDetectionRun,
    MLModelRegistry,
)
from app.models.quality import QualityReport
from app.schemas.explainability import GenerateExplainabilityRequest
from app.services.fault_detection_service import get_detection_run_or_404


def _align_readings_df(
    readings_list: list[dict[str, Any]],
    feature_names: list[str],
    medians: dict[str, float],
) -> tuple[pd.DataFrame, list[str]]:
    rows = []
    missing_cols: set[str] = set()
    for readings in readings_list:
        row: dict[str, float] = {}
        for fname in feature_names:
            if fname in readings and readings[fname] is not None:
                row[fname] = float(readings[fname])
            else:
                matched = None
                for k, v in readings.items():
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
                        matched = float(v)
                        break
                if matched is not None:
                    row[fname] = matched
                else:
                    row[fname] = float(medians.get(fname, 0.0))
                    missing_cols.add(fname)
        rows.append(row)
    return pd.DataFrame(rows)[feature_names], sorted(missing_cols)


def _compute_shap_matrix(
    model_obj: Any,
    model_type: str,
    X: pd.DataFrame,
    predicted_indices: np.ndarray,
) -> np.ndarray:
    """
    Compute per-sample SHAP attributions (shape: n_samples x n_features)
    across XGBoost, RandomForest, and IsolationForest via SHAP TreeExplainer.
    """
    explainer = shap.TreeExplainer(model_obj)
    shap_raw = explainer.shap_values(X)

    if isinstance(shap_raw, list):
        # List of (n_samples, n_features) per class
        out = np.zeros((len(X), X.shape[1]), dtype=float)
        for i, cls_idx in enumerate(predicted_indices):
            arr = np.asarray(shap_raw[int(cls_idx)])
            out[i] = arr[i]
        return out

    arr = np.asarray(shap_raw)
    if arr.ndim == 3:
        # Shape (n_samples, n_features, n_classes)
        out = np.zeros((len(X), X.shape[1]), dtype=float)
        for i, cls_idx in enumerate(predicted_indices):
            out[i] = arr[i, :, int(cls_idx)]
        return out

    if arr.ndim == 2:
        return arr

    return np.zeros((len(X), X.shape[1]), dtype=float)


def _compute_feedback_tracking(db: Session, equipment_id: int) -> dict[str, Any]:
    """Compare historical model predictions against technician-confirmed ground truth."""
    confirmed_cases = list(
        db.scalars(
            select(FaultInvestigationCase).where(
                FaultInvestigationCase.equipment_id == equipment_id,
                FaultInvestigationCase.technician_confirmed_fault.is_not(None),
            )
        ).all()
    )
    false_alarms = 0
    missed_detections = 0
    true_positives = 0
    true_negatives = 0

    for c in confirmed_cases:
        pred_is_fault = c.predicted_fault_category not in {"normal", "false_alarm_normal_operation"}
        actual_is_fault = c.technician_confirmed_fault not in {"normal", "false_alarm_normal_operation"}

        if pred_is_fault and not actual_is_fault:
            false_alarms += 1
        elif not pred_is_fault and actual_is_fault:
            missed_detections += 1
        elif pred_is_fault and actual_is_fault:
            true_positives += 1
        else:
            true_negatives += 1

    return {
        "verified_label_count": len(confirmed_cases),
        "true_positives": true_positives,
        "true_negatives": true_negatives,
        "false_alarms": false_alarms,
        "missed_detections": missed_detections,
    }


def generate_explainability_report(
    db: Session,
    payload: GenerateExplainabilityRequest,
    user_id: int,
) -> ExplainabilityReport:
    if payload.investigation_case_id is None and payload.detection_run_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either 'detection_run_id' or 'investigation_case_id'.",
        )

    case: Optional[FaultInvestigationCase] = None
    det_run: Optional[FaultDetectionRun] = None

    if payload.investigation_case_id is not None:
        case = db.get(FaultInvestigationCase, payload.investigation_case_id)
        if not case:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigation case not found.")
        if case.detection_run_id:
            det_run = get_detection_run_or_404(db, case.detection_run_id)
        equipment_id = case.equipment_id
    else:
        det_run = get_detection_run_or_404(db, payload.detection_run_id)  # type: ignore[arg-type]
        equipment_id = det_run.equipment_id

    # Choose model to explain
    model_id = payload.model_id or (case.model_id if case and case.model_id else None) or (
        det_run.classifier_model_id if det_run and det_run.classifier_model_id else (det_run.anomaly_model_id if det_run else None)
    )
    if not model_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No ML model associated with this investigation.")

    model_rec = db.get(MLModelRegistry, model_id)
    if not model_rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Registered ML model not found.")

    bundle = joblib.load(model_rec.artifact_path)
    model_obj = bundle["model"]
    feature_names: list[str] = bundle["feature_names"]
    medians: dict[str, float] = bundle["feature_medians"]

    # Gather target samples (either specific case + abnormal neighbors, or up to 25 run records)
    sample_records: list[dict[str, Any]] = []
    if case is not None:
        sample_records.append(
            {
                "timestamp": case.timestamp.isoformat(),
                "readings": case.sensor_snapshot,
                "label": case.predicted_fault_category,
                "confidence": case.confidence_score,
                "is_anomaly": case.is_open_set_unknown or case.predicted_fault_category != "normal",
            }
        )
    elif det_run is not None:
        # Prioritize abnormal samples then normal samples, up to 25
        ordered = sorted(det_run.anomalies, key=lambda r: (not r.is_anomaly, -r.anomaly_score))[:25]
        for r in ordered:
            sample_records.append(
                {
                    "timestamp": r.timestamp.isoformat(),
                    "readings": r.supporting_readings,
                    "label": r.classifier_prediction or r.operating_condition,
                    "confidence": r.classifier_confidence if r.classifier_confidence is not None else r.anomaly_score,
                    "is_anomaly": r.is_anomaly,
                }
            )

    if not sample_records:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No sensor sample records available to explain.",
        )

    X, missing_cols = _align_readings_df(
        [s["readings"] for s in sample_records], feature_names, medians
    )

    # Predictions & SHAP attributions
    if model_rec.task_type == "fault_classification":
        le = bundle["label_encoder"]
        proba = model_obj.predict_proba(X)
        pred_indices = np.argmax(proba, axis=1)
        pred_labels = [str(x) for x in le.inverse_transform(pred_indices)]
        confidences = [float(proba[i, pred_indices[i]]) for i in range(len(X))]
    else:
        pred_indices = np.zeros(len(X), dtype=int)
        iso_raw = model_obj.predict(X)
        pred_labels = ["abnormal" if p == -1 else "normal" for p in iso_raw]
        confidences = [float(s["confidence"]) for s in sample_records]

    shap_matrix = _compute_shap_matrix(model_obj, model_rec.model_type, X, pred_indices)

    mean_abs_shap = np.mean(np.abs(shap_matrix), axis=0)
    total_mag = float(np.sum(mean_abs_shap)) or 1.0
    global_importance = []
    for j, fname in enumerate(feature_names):
        global_importance.append(
            {
                "feature": fname,
                "mean_abs_shap": round(float(mean_abs_shap[j]), 5),
                "relative_share": round(float(mean_abs_shap[j] / total_mag), 4),
            }
        )
    global_importance.sort(key=lambda item: item["mean_abs_shap"], reverse=True)

    local_explanations = []
    for i, s in enumerate(sample_records[:10]):
        contribs = []
        for j, fname in enumerate(feature_names):
            val = float(shap_matrix[i, j])
            contribs.append(
                {
                    "feature": fname,
                    "feature_value": round(float(X.iloc[i, j]), 3),
                    "shap_value": round(val, 5),
                    "impact": "increases_prediction_score" if val >= 0 else "decreases_prediction_score",
                }
            )
        contribs.sort(key=lambda c: abs(c["shap_value"]), reverse=True)
        local_explanations.append(
            {
                "timestamp": s["timestamp"],
                "predicted_label": pred_labels[i],
                "model_confidence": round(confidences[i], 4),
                "top_contributions": contribs[:6],
            }
        )

    # Model disagreement check across Isolation Forest vs XGBoost vs RandomForest
    disagreement_detected = False
    disagreement_items: list[dict[str, Any]] = []
    companion_models = list(
        db.scalars(
            select(MLModelRegistry).where(
                MLModelRegistry.task_type == "fault_classification",
                MLModelRegistry.id != model_rec.id,
                MLModelRegistry.is_active.is_(True),
            )
        ).all()
    )
    if companion_models:
        comp = companion_models[0]
        try:
            comp_bundle = joblib.load(comp.artifact_path)
            X_comp, _ = _align_readings_df(
                [s["readings"] for s in sample_records],
                comp_bundle["feature_names"],
                comp_bundle["feature_medians"],
            )
            comp_preds = [
                str(x) for x in comp_bundle["label_encoder"].inverse_transform(comp_bundle["model"].predict(X_comp))
            ]
            for i in range(len(sample_records)):
                # Disagreement between two classifiers OR between IsolationForest anomaly and classifier normal
                if model_rec.task_type == "fault_classification" and pred_labels[i] != comp_preds[i]:
                    disagreement_detected = True
                    disagreement_items.append(
                        {
                            "timestamp": sample_records[i]["timestamp"],
                            "primary_model": f"{model_rec.name}: {pred_labels[i]}",
                            "companion_model": f"{comp.name}: {comp_preds[i]}",
                        }
                    )
                elif sample_records[i]["is_anomaly"] and comp_preds[i] == "normal":
                    disagreement_detected = True
                    disagreement_items.append(
                        {
                            "timestamp": sample_records[i]["timestamp"],
                            "primary_model": "IsolationForest: abnormal",
                            "companion_model": f"{comp.name}: normal",
                        }
                    )
        except Exception:
            pass

    # Reliability panel clearly separating: model confidence, data quality, measured performance, coverage
    latest_q = db.scalar(
        select(QualityReport)
        .where(QualityReport.equipment_id == equipment_id)
        .order_by(QualityReport.analyzed_at.desc())
        .limit(1)
    )
    data_quality_score = latest_q.overall_score if latest_q else None
    coverage = round(1.0 - (len(missing_cols) / max(len(feature_names), 1)), 4)

    limitations = [
        "SHAP feature attributions reflect statistical model behavior on training correlations, NOT physical causation.",
    ]
    if missing_cols:
        limitations.append(
            f"{len(missing_cols)} of {len(feature_names)} expected features were missing and median-imputed: {', '.join(missing_cols)}."
        )
    if data_quality_score is None or data_quality_score < 70:
        limitations.append("Data quality is unverified or below 70/100; interpret predictions cautiously.")
    if disagreement_detected:
        limitations.append("Model disagreement detected across ensemble models; human inspection recommended.")

    reliability_panel = {
        "model_confidence_avg": round(float(np.mean(confidences)), 4),
        "data_quality_score": data_quality_score,
        "data_trust_grade": latest_q.trust_grade if latest_q else "Unverified",
        "measured_performance": model_rec.evaluation_metrics,
        "feature_coverage_ratio": coverage,
        "missing_features_imputed": missing_cols,
        "limitations": limitations,
    }

    feedback = _compute_feedback_tracking(db, equipment_id)

    report = ExplainabilityReport(
        detection_run_id=det_run.id if det_run else None,
        investigation_case_id=case.id if case else None,
        equipment_id=equipment_id,
        model_id=model_rec.id,
        model_version=model_rec.version,
        dataset_description=str(model_rec.training_metadata.get("dataset_description", "Registered HVAC model")),
        training_date=model_rec.trained_at,
        global_feature_importance=global_importance,
        local_explanations=local_explanations,
        evaluation_metrics=model_rec.evaluation_metrics,
        feedback_tracking=feedback,
        model_disagreement_detected=disagreement_detected,
        disagreement_details={"disagreements": disagreement_items[:15], "count": len(disagreement_items)},
        reliability_panel=reliability_panel,
        non_causal_disclaimer=(
            "Important: Feature importance (SHAP) identifies which sensor inputs influenced the ML model's score. "
            "It does NOT prove physical causation. Use Module 10 (Causal Failure Investigation) and physical inspection to validate root causes."
        ),
        created_by=user_id,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report
