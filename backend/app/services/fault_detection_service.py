from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
import uuid

import joblib
import numpy as np
import pandas as pd
from fastapi import HTTPException, status
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder
from sklearn.utils.class_weight import compute_sample_weight
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from xgboost import XGBClassifier

from app.core.config import settings
from app.ml.train_baseline import (
    CANONICAL_HVAC_FEATURES,
    _compute_class_centroids,
    _compute_classification_metrics,
    train_and_register_baseline_models,
)
from app.models.equipment import Equipment
from app.models.fault_detection import (
    AnomalyDetectionRecord,
    FaultDetectionRun,
    MLModelRegistry,
)
from app.models.ingestion import SensorReading, SensorUpload
from app.models.quality import CleanedSensorReading, QualityReport
from app.schemas.fault_detection import (
    ModelSelectionRecommendationOut,
    RunFaultDetectionRequest,
    TrainClassifierRequest,
    TrainIsolationForestRequest,
)
from app.services import governance_service


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def build_sensor_type_matrix(
    db: Session,
    upload: SensorUpload,
    use_cleaned_data: bool = True,
) -> tuple[pd.DataFrame, Optional[QualityReport], dict[str, str]]:
    """
    Pivot an upload's telemetry into a time-ordered DataFrame keyed by canonical
    HVAC sensor_type (temperature, humidity, pressure, airflow, vibration, fan_speed,
    valve_position, energy_consumption), preserving original sensor_name mapping.
    """
    latest_report = db.scalar(
        select(QualityReport)
        .where(QualityReport.upload_id == upload.id)
        .order_by(QualityReport.analyzed_at.desc())
        .limit(1)
    )

    records: list[dict[str, Any]] = []
    type_to_col_name: dict[str, str] = {}

    if use_cleaned_data and latest_report is not None:
        cleaned = list(
            db.scalars(
                select(CleanedSensorReading)
                .where(CleanedSensorReading.report_id == latest_report.id)
                .order_by(CleanedSensorReading.timestamp.asc())
            ).all()
        )
        for r in cleaned:
            if r.cleaned_value is None:
                continue
            key = r.sensor_type if r.sensor_type != "other" else r.sensor_name
            type_to_col_name[key] = r.sensor_name
            records.append(
                {
                    "timestamp": _ensure_utc(r.timestamp),
                    "feature_key": key,
                    "value": float(r.cleaned_value),
                }
            )

    if not records:
        valid_rows = list(
            db.scalars(
                select(SensorReading)
                .where(
                    SensorReading.upload_id == upload.id,
                    SensorReading.is_valid.is_(True),
                    SensorReading.is_duplicate.is_(False),
                    SensorReading.timestamp.is_not(None),
                    SensorReading.numeric_value.is_not(None),
                )
                .order_by(SensorReading.timestamp.asc())
            ).all()
        )
        for r in valid_rows:
            key = r.sensor_type if r.sensor_type != "other" else r.sensor_name
            type_to_col_name[key] = r.sensor_name
            records.append(
                {
                    "timestamp": _ensure_utc(r.timestamp),  # type: ignore[arg-type]
                    "feature_key": key,
                    "value": float(r.numeric_value),  # type: ignore[arg-type]
                }
            )

    if not records:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No validated sensor records available for fault detection.",
        )

    df_long = pd.DataFrame(records)
    df_wide = df_long.pivot_table(
        index="timestamp",
        columns="feature_key",
        values="value",
        aggfunc="mean",
    ).sort_index(ascending=True)
    df_wide = df_wide.ffill().dropna(how="all")
    return df_wide, latest_report, type_to_col_name


def align_features_for_model(
    df_wide: pd.DataFrame,
    model_feature_names: list[str],
    feature_medians: dict[str, float],
) -> tuple[pd.DataFrame, list[str]]:
    """
    Align input matrix to expected model features, imputing missing sensor features
    with stored training medians and tracking which features were imputed.
    """
    aligned = pd.DataFrame(index=df_wide.index)
    missing_imputed: list[str] = []

    for fname in model_feature_names:
        if fname in df_wide.columns:
            col_series = df_wide[fname].astype(float)
            if col_series.isna().any():
                col_series = col_series.fillna(feature_medians.get(fname, 0.0))
            aligned[fname] = col_series
        else:
            aligned[fname] = float(feature_medians.get(fname, 0.0))
            missing_imputed.append(fname)

    return aligned, missing_imputed


def recommend_models_for_equipment(
    db: Session,
    equipment_id: int,
    upload_id: Optional[int] = None,
) -> ModelSelectionRecommendationOut:
    train_and_register_baseline_models(db)
    eq = db.get(Equipment, equipment_id)
    if not eq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    available_types: list[str] = []
    if upload_id is not None:
        upload = db.get(SensorUpload, upload_id)
        if upload:
            df_wide, _, _ = build_sensor_type_matrix(db, upload, use_cleaned_data=True)
            available_types = [str(c) for c in df_wide.columns]
    else:
        rows = db.scalars(
            select(SensorReading.sensor_type)
            .where(SensorReading.equipment_id == equipment_id, SensorReading.is_valid.is_(True))
            .distinct()
        ).all()
        available_types = list(rows)

    all_models = list(
        db.scalars(select(MLModelRegistry).where(MLModelRegistry.is_active.is_(True))).all()
    )

    def _pick_best(task: str) -> Optional[MLModelRegistry]:
        candidates = [m for m in all_models if m.task_type == task]
        if not candidates:
            return None
        scored = []
        avail_set = set(available_types)
        for m in candidates:
            cat_match = 1 if (m.equipment_category == eq.category or m.equipment_category == "all") else 0
            overlap = len(avail_set.intersection(set(m.feature_names))) if avail_set else len(m.feature_names)
            scored.append((cat_match, overlap, m.id, m))
        scored.sort(key=lambda t: (t[0], t[1], t[2]), reverse=True)
        return scored[0][3]

    rec_anom = _pick_best("anomaly_detection")
    rec_clf = _pick_best("fault_classification")

    reason = (
        f"Selected models matching equipment category '{eq.category}' and "
        f"{len(available_types)} available sensor feature type(s)."
    )
    return ModelSelectionRecommendationOut(
        equipment_id=eq.id,
        equipment_category=eq.category,
        available_sensor_types=available_types,
        recommended_anomaly_model=rec_anom,  # type: ignore[arg-type]
        recommended_classifier_model=rec_clf,  # type: ignore[arg-type]
        selection_reason=reason,
    )


def train_custom_isolation_forest(
    db: Session,
    payload: TrainIsolationForestRequest,
    user_id: int,
) -> MLModelRegistry:
    upload = db.get(SensorUpload, payload.upload_id)
    if not upload:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upload not found.")

    df_wide, _, _ = build_sensor_type_matrix(db, upload, use_cleaned_data=True)
    if len(df_wide) < 10:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least 10 valid timestamp samples are required to train an Isolation Forest model.",
        )

    feature_names = [str(c) for c in df_wide.columns]
    medians = {c: float(df_wide[c].median()) for c in feature_names}
    X = df_wide[feature_names].fillna(pd.Series(medians))

    iso = IsolationForest(
        n_estimators=payload.n_estimators,
        contamination=payload.contamination,
        random_state=42,
    )
    iso.fit(X)
    scores = iso.decision_function(X)

    registry_dir = Path(settings.MODEL_REGISTRY_DIR)
    registry_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = registry_dir / f"custom_iforest_{uuid.uuid4().hex[:8]}.joblib"
    joblib.dump(
        {
            "model": iso,
            "feature_names": feature_names,
            "feature_medians": medians,
            "score_min": float(np.min(scores)),
            "score_max": float(np.max(scores)),
            "background_sample": X.sample(n=min(60, len(X)), random_state=42).to_dict(orient="records"),
        },
        artifact_path,
    )

    version_count = len(
        list(db.scalars(select(MLModelRegistry).where(MLModelRegistry.name == payload.name)).all())
    )
    model_rec = MLModelRegistry(
        name=payload.name.strip(),
        version=f"1.{version_count}.0",
        model_type="isolation_forest",
        equipment_category=payload.equipment_category,
        task_type="anomaly_detection",
        artifact_path=str(artifact_path),
        feature_names=feature_names,
        class_labels=["normal", "abnormal"],
        training_metadata={
            "dataset_description": f"Operational upload #{upload.id} ({upload.original_filename})",
            "train_samples": int(len(X)),
            "contamination": payload.contamination,
            "missing_feature_strategy": "median_imputation_from_training_distribution",
        },
        evaluation_metrics={
            "evaluated_on_labeled_data": False,
            "evaluation_note": "Unsupervised model trained without labeled fault ground truth; anomaly rate reflects configured contamination rather than verified accuracy.",
            "in_sample_flagged_rate": round(float(np.mean(iso.predict(X) == -1)), 4),
        },
        is_baseline=False,
        is_active=True,
        trained_at=datetime.now(timezone.utc),
        created_by=user_id,
    )
    db.add(model_rec)
    db.commit()
    db.refresh(model_rec)
    return model_rec


def train_custom_classifier(
    db: Session,
    payload: TrainClassifierRequest,
    user_id: int,
) -> MLModelRegistry:
    if not payload.labeled_records or len(payload.labeled_records) < 20:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least 20 labeled records with a 'label' field are required to train and evaluate a supervised fault classifier.",
        )

    df = pd.DataFrame(payload.labeled_records)
    if "label" not in df.columns:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Each labeled record must include a 'label' column.",
        )

    feature_names = [c for c in df.columns if c != "label"]
    if not feature_names:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No feature columns provided.")

    X = df[feature_names].apply(pd.to_numeric, errors="coerce")
    medians = {c: float(X[c].median()) if not X[c].dropna().empty else 0.0 for c in feature_names}
    X = X.fillna(pd.Series(medians))
    y_raw = df["label"].astype(str)

    if y_raw.nunique() < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least 2 distinct fault/normal classes are required for supervised classification.",
        )

    le = LabelEncoder()
    y_enc = le.fit_transform(y_raw)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y_enc, test_size=0.25, stratify=y_enc, random_state=42
    )

    if payload.algorithm == "xgboost_classifier":
        weights = compute_sample_weight(class_weight="balanced", y=y_train)
        clf = XGBClassifier(
            n_estimators=100,
            max_depth=4,
            learning_rate=0.1,
            eval_metric="mlogloss",
            random_state=42,
        )
        clf.fit(X_train, y_train, sample_weight=weights)
        imbalance_strategy = "balanced_inverse_frequency_sample_weights"
    else:
        clf = RandomForestClassifier(
            n_estimators=120,
            max_depth=8,
            class_weight="balanced",
            random_state=42,
        )
        clf.fit(X_train, y_train)
        imbalance_strategy = "sklearn_balanced_class_weight"

    y_pred = clf.predict(X_test)
    y_proba = clf.predict_proba(X_test)
    metrics = _compute_classification_metrics(y_test, y_pred, y_proba, list(le.classes_))
    open_set_stats = _compute_class_centroids(X_train, y_train, list(le.classes_))

    registry_dir = Path(settings.MODEL_REGISTRY_DIR)
    registry_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = registry_dir / f"custom_{payload.algorithm}_{uuid.uuid4().hex[:8]}.joblib"
    joblib.dump(
        {
            "model": clf,
            "label_encoder": le,
            "feature_names": feature_names,
            "feature_medians": medians,
            "open_set_stats": open_set_stats,
            "background_sample": X_train.sample(n=min(60, len(X_train)), random_state=42).to_dict(orient="records"),
        },
        artifact_path,
    )

    version_count = len(
        list(db.scalars(select(MLModelRegistry).where(MLModelRegistry.name == payload.name)).all())
    )
    model_rec = MLModelRegistry(
        name=payload.name.strip(),
        version=f"1.{version_count}.0",
        model_type=payload.algorithm,
        equipment_category=payload.equipment_category,
        task_type="fault_classification",
        artifact_path=str(artifact_path),
        feature_names=feature_names,
        class_labels=list(le.classes_),
        training_metadata={
            "dataset_description": payload.dataset_description,
            "train_samples": int(len(X_train)),
            "test_samples": int(len(X_test)),
            "class_distribution": y_raw.value_counts().to_dict(),
            "class_imbalance_strategy": imbalance_strategy,
            "missing_feature_strategy": "median_imputation_from_training_distribution",
        },
        evaluation_metrics=metrics,
        is_baseline=False,
        is_active=True,
        trained_at=datetime.now(timezone.utc),
        created_by=user_id,
    )
    db.add(model_rec)
    db.commit()
    db.refresh(model_rec)
    return model_rec


def run_fault_detection(
    db: Session,
    payload: RunFaultDetectionRequest,
    user_id: int,
) -> FaultDetectionRun:
    train_and_register_baseline_models(db, user_id=user_id)

    upload = db.get(SensorUpload, payload.upload_id)
    if not upload:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sensor upload not found.")

    df_wide, quality_report, type_to_col = build_sensor_type_matrix(
        db, upload, use_cleaned_data=payload.use_cleaned_data
    )

    # Resolve models (selected explicitly or via equipment/feature recommendation)
    rec = recommend_models_for_equipment(db, upload.equipment_id, upload_id=upload.id)
    anom_id = payload.anomaly_model_id or (
        rec.recommended_anomaly_model.id if rec.recommended_anomaly_model else None
    )
    anom_model_rec = db.get(MLModelRegistry, anom_id) if anom_id else None
    if not anom_model_rec or anom_model_rec.task_type != "anomaly_detection":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Anomaly detection model not found.")

    clf_id = payload.classifier_model_id or (
        rec.recommended_classifier_model.id if rec.recommended_classifier_model else None
    )
    clf_model_rec = db.get(MLModelRegistry, clf_id) if clf_id else None

    anom_bundle = joblib.load(anom_model_rec.artifact_path)
    iso_model = anom_bundle["model"]
    X_anom, missing_anom = align_features_for_model(
        df_wide, anom_bundle["feature_names"], anom_bundle["feature_medians"]
    )
    raw_decision = iso_model.decision_function(X_anom)
    iso_preds = iso_model.predict(X_anom)  # -1 = anomaly, 1 = normal

    # Normalize anomaly score into [0, 1] where >= 0.5 indicates abnormal deviation
    s_min = min(float(anom_bundle.get("score_min", -0.2)), float(np.min(raw_decision)))
    s_max = max(float(anom_bundle.get("score_max", 0.2)), float(np.max(raw_decision)), s_min + 1e-6)

    clf_preds_labels: list[Optional[str]] = [None] * len(df_wide)
    clf_confidences: list[Optional[float]] = [None] * len(df_wide)
    if clf_model_rec is not None:
        clf_bundle = joblib.load(clf_model_rec.artifact_path)
        clf_model = clf_bundle["model"]
        le = clf_bundle["label_encoder"]
        X_clf, _ = align_features_for_model(
            df_wide, clf_bundle["feature_names"], clf_bundle["feature_medians"]
        )
        proba = clf_model.predict_proba(X_clf)
        best_idx = np.argmax(proba, axis=1)
        decoded = le.inverse_transform(best_idx)
        for i in range(len(df_wide)):
            clf_preds_labels[i] = str(decoded[i])
            clf_confidences[i] = round(float(proba[i, best_idx[i]]), 4)

    detection_run = FaultDetectionRun(
        equipment_id=upload.equipment_id,
        upload_id=upload.id,
        quality_report_id=quality_report.id if quality_report else None,
        anomaly_model_id=anom_model_rec.id,
        classifier_model_id=clf_model_rec.id if clf_model_rec else None,
        overall_condition="normal",
        total_samples=len(df_wide),
        anomaly_count=0,
        fault_prediction_count=0,
        quality_score_at_run=quality_report.overall_score if quality_report else None,
        created_by=user_id,
    )
    db.add(detection_run)
    db.flush()

    records_to_save: list[AnomalyDetectionRecord] = []
    anomaly_count = 0
    fault_pred_count = 0

    for idx, ts in enumerate(df_wide.index):
        raw_score = float(raw_decision[idx])
        is_anom = bool(iso_preds[idx] == -1)
        # Map decision_function (<0 anomaly, >0 normal) to intuitive 0..1 score
        norm_score = float(np.clip(0.5 - raw_score / max(abs(s_max - s_min), 0.2), 0.0, 1.0))
        if is_anom:
            norm_score = max(norm_score, 0.55)
            anomaly_count += 1

        c_label = clf_preds_labels[idx]
        c_conf = clf_confidences[idx]
        if c_label and c_label != "normal":
            fault_pred_count += 1

        if is_anom and c_label and c_label != "normal":
            distinction = (
                f"Statistical anomaly detected (Isolation Forest score {norm_score:.2f}); "
                f"supervised classifier suggests '{c_label}' ({(c_conf or 0)*100:.1f}% confidence). "
                "Pending technician confirmation — model output is NOT a confirmed fault diagnosis."
            )
        elif is_anom:
            distinction = (
                f"Statistical anomaly detected (Isolation Forest score {norm_score:.2f}) without a high-severity fault label. "
                "Indicates operating deviation from baseline, NOT a confirmed equipment fault."
            )
        elif c_label and c_label != "normal":
            distinction = (
                f"Classifier predicts '{c_label}' ({(c_conf or 0)*100:.1f}% confidence) within normal Isolation Forest envelope; "
                "investigate via Module 07/10 before confirming fault."
            )
        else:
            distinction = "Operating telemetry falls within baseline normal envelope."

        supporting = {
            type_to_col.get(str(col), str(col)): round(float(df_wide.iloc[idx][col]), 3)
            for col in df_wide.columns
            if not pd.isna(df_wide.iloc[idx][col])
        }

        records_to_save.append(
            AnomalyDetectionRecord(
                detection_run_id=detection_run.id,
                equipment_id=upload.equipment_id,
                timestamp=ts.to_pydatetime(),
                anomaly_score=round(norm_score, 4),
                raw_decision_score=round(raw_score, 4),
                is_anomaly=is_anom,
                operating_condition="abnormal" if (is_anom or (c_label and c_label != "normal")) else "normal",
                classifier_prediction=c_label,
                classifier_confidence=c_conf,
                distinction_note=distinction,
                supporting_readings=supporting,
                missing_features_imputed=missing_anom,
            )
        )

    detection_run.anomaly_count = anomaly_count
    detection_run.fault_prediction_count = fault_pred_count
    if fault_pred_count > 0:
        detection_run.overall_condition = "fault_predicted"
    elif anomaly_count > 0:
        detection_run.overall_condition = "abnormal_anomaly_detected"
    else:
        detection_run.overall_condition = "normal"

    detection_run.summary = {
        "anomaly_rate": round(anomaly_count / len(df_wide), 4),
        "missing_features_imputed": missing_anom,
        "anomaly_model_evaluated": bool(anom_model_rec.evaluation_metrics.get("evaluated_on_labeled_data", False)),
        "classifier_evaluated": bool(clf_model_rec.evaluation_metrics.get("evaluated_on_labeled_data", False)) if clf_model_rec else False,
        "diagnosis_disclaimer": "Anomaly scores and classifier outputs are probabilistic screening signals and require investigation/confirmation.",
    }

    db.bulk_save_objects(records_to_save)
    if anomaly_count > 0 or fault_pred_count > 0:
        governance_service.create_notification(
            db,
            category="fault_alert",
            severity="critical" if fault_pred_count > 0 else "warning",
            title=f"Fault Detection Alert — Equipment #{upload.equipment_id}",
            message=f"Detected {anomaly_count} anomaly record(s) and {fault_pred_count} fault prediction(s) in run #{detection_run.id}.",
            equipment_id=upload.equipment_id,
            link_path="/fault-detection",
        )
    governance_service.record_audit_log(
        db,
        module="fault_detection",
        action="run_detection",
        entity_type="fault_detection_run",
        entity_id=detection_run.id,
        actor_user_id=user_id,
        details={"condition": detection_run.overall_condition, "anomaly_count": anomaly_count},
    )
    db.commit()
    return get_detection_run_or_404(db, detection_run.id)


def get_detection_run_or_404(db: Session, run_id: int) -> FaultDetectionRun:
    run = db.scalar(
        select(FaultDetectionRun)
        .options(joinedload(FaultDetectionRun.anomalies))
        .where(FaultDetectionRun.id == run_id)
    )
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Fault detection run not found.")
    return run
