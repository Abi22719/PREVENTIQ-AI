from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
import uuid

import joblib
import numpy as np
import pandas as pd
from fastapi import HTTPException, status
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder
from sklearn.utils.class_weight import compute_sample_weight
from sqlalchemy import select
from sqlalchemy.orm import Session
from xgboost import XGBClassifier

from app.core.config import settings
from app.ml.train_baseline import (
    CANONICAL_HVAC_FEATURES,
    HVAC_FAULT_CLASSES,
    _compute_class_centroids,
    _compute_classification_metrics,
    generate_hvac_reference_dataset,
    train_and_register_baseline_models,
)
from app.models.equipment import Equipment
from app.models.fault_detection import MLModelRegistry
from app.models.learning import MaintenanceOutcomeFeedback, ModelRetrainingRun
from app.schemas.learning import (
    AdminModelDecisionRequest,
    ContinuousLearningDashboardOut,
    CreateOutcomeFeedbackRequest,
    TriggerRetrainingRequest,
    VerifyFeedbackGroundTruthRequest,
)
from app.services import governance_service


def _infer_outcome_from_readings(before: dict[str, float], after: dict[str, float]) -> str:
    if not before or not after:
        return "inconclusive"
    improvements = 0
    regressions = 0
    # Check common HVAC health metrics (pressure drop, vibration, power, temp)
    for key in set(before.keys()).intersection(set(after.keys())):
        b = float(before[key])
        a = float(after[key])
        kl = key.lower()
        if "vibr" in kl or "press" in kl or "power" in kl or "kw" in kl or "temp" in kl:
            if a < b * 0.92:
                improvements += 1
            elif a > b * 1.05:
                regressions += 1
        elif "flow" in kl or "cfm" in kl:
            if a > b * 1.08:
                improvements += 1
            elif a < b * 0.95:
                regressions += 1

    if improvements > 0 and regressions == 0:
        return "improved"
    if regressions > 0 and improvements == 0:
        return "returned"
    if improvements == 0 and regressions == 0:
        return "persisted"
    return "inconclusive"


def record_outcome_feedback(
    db: Session,
    payload: CreateOutcomeFeedbackRequest,
    user_id: int,
) -> MaintenanceOutcomeFeedback:
    eq = db.get(Equipment, payload.equipment_id)
    if not eq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    outcome = payload.outcome_status
    if outcome == "auto":
        outcome = _infer_outcome_from_readings(payload.before_readings, payload.after_readings)

    # IMPORTANT: Never automatically treat unverified user feedback as ground truth
    fb = MaintenanceOutcomeFeedback(
        equipment_id=eq.id,
        work_order_id=payload.work_order_id,
        optimization_run_id=payload.optimization_run_id,
        investigation_case_id=payload.investigation_case_id,
        recommendation_decision=payload.recommendation_decision,
        original_predicted_fault=payload.original_predicted_fault,
        technician_confirmed_fault=payload.technician_confirmed_fault,
        is_ground_truth_verified=False,
        maintenance_action_taken=payload.maintenance_action_taken,
        replaced_components=payload.replaced_components,
        before_readings=payload.before_readings,
        after_readings=payload.after_readings,
        outcome_status=outcome,
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return fb


def verify_feedback_as_ground_truth(
    db: Session,
    feedback_id: int,
    payload: VerifyFeedbackGroundTruthRequest,
    verifier_user_id: int,
) -> MaintenanceOutcomeFeedback:
    fb = db.get(MaintenanceOutcomeFeedback, feedback_id)
    if not fb:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Feedback record not found.")

    fb.technician_confirmed_fault = payload.verified_fault_label.strip()
    fb.is_ground_truth_verified = True
    fb.verified_by = verifier_user_id
    fb.verified_at = datetime.now(timezone.utc)
    if payload.outcome_status:
        fb.outcome_status = payload.outcome_status
    if payload.notes:
        fb.notes = payload.notes
    db.commit()
    db.refresh(fb)
    return fb


def compute_learning_dashboard(db: Session) -> ContinuousLearningDashboardOut:
    train_and_register_baseline_models(db)
    all_fb = list(db.scalars(select(MaintenanceOutcomeFeedback)).all())
    verified = [f for f in all_fb if f.is_ground_truth_verified]

    outcome_counts = {"improved": 0, "persisted": 0, "returned": 0, "inconclusive": 0}
    decision_counts = {"accepted": 0, "rejected": 0, "postponed": 0}
    for f in all_fb:
        outcome_counts[f.outcome_status] = outcome_counts.get(f.outcome_status, 0) + 1
        decision_counts[f.recommendation_decision] = decision_counts.get(f.recommendation_decision, 0) + 1

    comparable = [
        f for f in verified
        if f.original_predicted_fault is not None and f.technician_confirmed_fault is not None
    ]
    sufficient = len(comparable) >= 3

    fa_rate = None
    md_rate = None
    confirmed_rate = None
    if sufficient:
        fa = 0
        md = 0
        exact_match = 0
        pred_pos = 0
        actual_pos = 0
        for f in comparable:
            pred = f.original_predicted_fault
            actual = f.technician_confirmed_fault
            pred_is_fault = pred not in {"normal", "normal_operation", "false_alarm_normal_operation"}
            act_is_fault = actual not in {"normal", "normal_operation", "false_alarm_normal_operation"}
            if pred_is_fault:
                pred_pos += 1
            if act_is_fault:
                actual_pos += 1
            if pred_is_fault and not act_is_fault:
                fa += 1
            elif not pred_is_fault and act_is_fault:
                md += 1
            if pred == actual:
                exact_match += 1

        fa_rate = round(fa / max(pred_pos, 1), 4)
        md_rate = round(md / max(actual_pos, 1), 4)
        confirmed_rate = round(exact_match / len(comparable), 4)

    active_clf = db.scalar(
        select(MLModelRegistry)
        .where(MLModelRegistry.task_type == "fault_classification", MLModelRegistry.is_active.is_(True))
        .order_by(MLModelRegistry.trained_at.desc())
        .limit(1)
    )

    return ContinuousLearningDashboardOut(
        total_feedback_records=len(all_fb),
        verified_ground_truth_count=len(verified),
        unverified_feedback_count=len(all_fb) - len(verified),
        sufficient_labels_for_rates=sufficient,
        false_alarm_rate=fa_rate,
        missed_detection_rate=md_rate,
        confirmed_diagnosis_rate=confirmed_rate,
        outcome_breakdown=outcome_counts,
        decision_breakdown=decision_counts,
        active_classifier_version=f"{active_clf.name} v{active_clf.version}" if active_clf else None,
        ground_truth_policy_note=(
            "Only verified feedback records (is_ground_truth_verified=True) are included in performance metrics "
            "and controlled retraining datasets. Unverified field notes are never treated as ground truth."
        ),
    )


def _map_before_readings_to_canonical(readings: dict[str, float]) -> dict[str, float]:
    out: dict[str, float] = {}
    for k, v in readings.items():
        kl = k.lower()
        if "temp" in kl:
            out["temperature"] = float(v)
        elif "humid" in kl or "rh" in kl:
            out["humidity"] = float(v)
        elif "press" in kl:
            out["pressure"] = float(v)
        elif "flow" in kl or "cfm" in kl:
            out["airflow"] = float(v)
        elif "vibr" in kl:
            out["vibration"] = float(v)
        elif "speed" in kl or "rpm" in kl:
            out["fan_speed"] = float(v)
        elif "valve" in kl or "damper" in kl:
            out["valve_position"] = float(v)
        elif "power" in kl or "kw" in kl or "energy" in kl:
            out["energy_consumption"] = float(v)
    return out


def trigger_controlled_retraining(
    db: Session,
    payload: TriggerRetrainingRequest,
    user_id: int,
) -> ModelRetrainingRun:
    train_and_register_baseline_models(db, user_id=user_id)

    fb_stmt = select(MaintenanceOutcomeFeedback).where(
        MaintenanceOutcomeFeedback.is_ground_truth_verified.is_(True),
        MaintenanceOutcomeFeedback.technician_confirmed_fault.is_not(None),
    )
    if payload.equipment_id is not None:
        fb_stmt = fb_stmt.where(MaintenanceOutcomeFeedback.equipment_id == payload.equipment_id)
    verified_fb = list(db.scalars(fb_stmt).all())
    if not verified_fb:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Controlled retraining requires at least 1 verified ground-truth feedback record. Unverified feedback is excluded.",
        )

    base_model = (
        db.get(MLModelRegistry, payload.base_model_id)
        if payload.base_model_id
        else db.scalar(
            select(MLModelRegistry)
            .where(MLModelRegistry.task_type == "fault_classification", MLModelRegistry.is_active.is_(True))
            .order_by(MLModelRegistry.trained_at.desc())
            .limit(1)
        )
    )
    if not base_model:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active base classifier model not found.")

    # Combine reference HVAC baseline dataset with verified field feedback samples
    ref_df = generate_hvac_reference_dataset(seed=42)
    medians = {c: float(ref_df[c].median()) for c in CANONICAL_HVAC_FEATURES}

    fb_rows = []
    for f in verified_fb:
        lbl = f.technician_confirmed_fault
        if lbl not in HVAC_FAULT_CLASSES:
            continue
        mapped = _map_before_readings_to_canonical(f.before_readings)
        if mapped:
            row = {c: mapped.get(c, medians[c]) for c in CANONICAL_HVAC_FEATURES}
            row["label"] = lbl
            fb_rows.append(row)

    full_df = pd.concat([ref_df, pd.DataFrame(fb_rows)], ignore_index=True) if fb_rows else ref_df

    le = LabelEncoder()
    le.fit(HVAC_FAULT_CLASSES)
    X = full_df[CANONICAL_HVAC_FEATURES]
    y_enc = le.transform(full_df["label"])

    X_train, X_test, y_train, y_test = train_test_split(
        X, y_enc, test_size=0.25, stratify=y_enc, random_state=99
    )
    weights = compute_sample_weight(class_weight="balanced", y=y_train)
    clf = XGBClassifier(
        n_estimators=125,
        max_depth=4,
        learning_rate=0.08,
        eval_metric="mlogloss",
        random_state=99,
    )
    clf.fit(X_train, y_train, sample_weight=weights)
    y_pred = clf.predict(X_test)
    y_proba = clf.predict_proba(X_test)
    metrics = _compute_classification_metrics(y_test, y_pred, y_proba, list(le.classes_))
    eval_passed = float(metrics.get("f1_weighted", 0.0)) >= payload.min_f1_threshold

    open_set_stats = _compute_class_centroids(X_train, y_train, list(le.classes_))
    registry_dir = Path(settings.MODEL_REGISTRY_DIR)
    registry_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = registry_dir / f"retrained_xgb_{uuid.uuid4().hex[:8]}.joblib"
    joblib.dump(
        {
            "model": clf,
            "label_encoder": le,
            "feature_names": CANONICAL_HVAC_FEATURES,
            "feature_medians": {c: float(X_train[c].median()) for c in CANONICAL_HVAC_FEATURES},
            "open_set_stats": open_set_stats,
            "background_sample": X_train.sample(n=min(60, len(X_train)), random_state=42).to_dict(orient="records"),
        },
        artifact_path,
    )

    existing_versions = len(
        list(db.scalars(select(MLModelRegistry).where(MLModelRegistry.model_type == "xgboost_classifier")).all())
    )
    candidate = MLModelRegistry(
        name="HVAC-Continuous-XGBoost-Classifier",
        version=f"1.{existing_versions}.0",
        model_type="xgboost_classifier",
        equipment_category=base_model.equipment_category,
        task_type="fault_classification",
        artifact_path=str(artifact_path),
        feature_names=CANONICAL_HVAC_FEATURES,
        class_labels=list(le.classes_),
        training_metadata={
            "dataset_description": f"Baseline + {len(verified_fb)} verified field feedback record(s)",
            "verified_feedback_count": len(verified_fb),
            "train_samples": int(len(X_train)),
            "test_samples": int(len(X_test)),
            "class_imbalance_strategy": "balanced_inverse_frequency_sample_weights",
        },
        evaluation_metrics=metrics,
        is_baseline=False,
        is_active=False,  # MUST await Admin approval before deployment!
        trained_at=datetime.now(timezone.utc),
        created_by=user_id,
    )
    db.add(candidate)
    db.flush()

    retrain_run = ModelRetrainingRun(
        base_model_id=base_model.id,
        candidate_model_id=candidate.id,
        previous_active_model_id=base_model.id,
        trigger_reason=payload.trigger_reason,
        verified_feedback_count_used=len(verified_fb),
        evaluation_metrics=metrics,
        evaluation_passed=eval_passed,
        deployment_status="awaiting_admin_approval",
        created_by=user_id,
    )
    db.add(retrain_run)
    db.commit()
    db.refresh(retrain_run)
    return retrain_run


def admin_decide_retrained_model(
    db: Session,
    retrain_run_id: int,
    payload: AdminModelDecisionRequest,
    admin_user_id: int,
) -> ModelRetrainingRun:
    run = db.get(ModelRetrainingRun, retrain_run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Retraining run not found.")
    if run.deployment_status != "awaiting_admin_approval":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Retraining run is already '{run.deployment_status}'.",
        )

    candidate = db.get(MLModelRegistry, run.candidate_model_id) if run.candidate_model_id else None
    if payload.decision == "deploy":
        if not run.evaluation_passed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot deploy candidate model because evaluation gate did not pass.",
            )
        if not candidate:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate model not found.")

        # Deactivate previous active classifier and activate candidate
        active_clfs = list(
            db.scalars(
                select(MLModelRegistry).where(
                    MLModelRegistry.task_type == "fault_classification",
                    MLModelRegistry.is_active.is_(True),
                )
            ).all()
        )
        for m in active_clfs:
            m.is_active = False
        candidate.is_active = True
        run.deployment_status = "deployed"
    else:
        run.deployment_status = "rejected"

    run.approved_by = admin_user_id
    run.approved_at = datetime.now(timezone.utc)
    run.admin_notes = payload.admin_notes
    governance_service.record_audit_log(
        db,
        module="learning",
        action=f"model_{payload.decision}",
        entity_type="model_retraining_run",
        entity_id=run.id,
        actor_user_id=admin_user_id,
        details={"candidate_model_id": run.candidate_model_id},
    )
    db.commit()
    db.refresh(run)
    return run


def admin_rollback_model(
    db: Session,
    retrain_run_id: int,
    admin_user_id: int,
    notes: str = "",
) -> ModelRetrainingRun:
    run = db.get(ModelRetrainingRun, retrain_run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Retraining run not found.")
    if run.deployment_status != "deployed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only a currently 'deployed' retraining run can be rolled back.",
        )

    candidate = db.get(MLModelRegistry, run.candidate_model_id) if run.candidate_model_id else None
    previous = db.get(MLModelRegistry, run.previous_active_model_id) if run.previous_active_model_id else None
    if not previous:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No previous model version recorded for rollback.")

    if candidate:
        candidate.is_active = False
    previous.is_active = True
    run.deployment_status = "rolled_back"
    run.admin_notes = notes or "Rolled back by administrator."
    run.approved_by = admin_user_id
    run.approved_at = datetime.now(timezone.utc)
    governance_service.record_audit_log(
        db,
        module="learning",
        action="model_rollback",
        entity_type="model_retraining_run",
        entity_id=run.id,
        actor_user_id=admin_user_id,
        details={"restored_model_id": run.previous_active_model_id},
    )
    db.commit()
    db.refresh(run)
    return run
