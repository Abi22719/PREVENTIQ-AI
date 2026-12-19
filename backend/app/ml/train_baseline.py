"""
Baseline training script for PREVENTIQ AI Module 06 (Multi-Model HVAC Fault Detection).

Trains and evaluates:
1. A baseline Isolation Forest anomaly detector on normal HVAC operating samples
   (using canonical HVAC sensor features compatible with sample datasets).
2. A baseline XGBoost multi-class HVAC fault classifier (and RandomForest companion)
   on a stratified, imbalanced labeled HVAC diagnostic dataset with genuine holdout
   evaluation metrics (precision, recall, F1-score, PR-AUC, confusion matrix).

Can be run standalone:
    python -m app.ml.train_baseline
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import uuid

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder, label_binarize
from sklearn.utils.class_weight import compute_sample_weight
from sqlalchemy import select
from sqlalchemy.orm import Session
from xgboost import XGBClassifier

from app.core.config import settings
from app.models.fault_detection import MLModelRegistry


CANONICAL_HVAC_FEATURES = [
    "temperature",
    "humidity",
    "pressure",
    "airflow",
    "vibration",
    "fan_speed",
    "valve_position",
    "energy_consumption",
]

HVAC_FAULT_CLASSES = [
    "normal",
    "filter_restriction",
    "fan_degradation",
    "stuck_damper",
    "valve_malfunction",
    "coil_performance_issue",
    "sensor_malfunction",
]


def generate_hvac_reference_dataset(seed: int = 42) -> pd.DataFrame:
    """
    Generate a physically grounded, class-imbalanced HVAC dataset covering normal
    operation and six canonical HVAC fault modes for baseline model training & evaluation.
    """
    rng = np.random.default_rng(seed)

    def _sample_class(label: str, n: int) -> pd.DataFrame:
        # Nominal AHU ranges matching sample_data/ahu_01_sample.csv
        temp = rng.normal(13.6, 0.45, n)
        hum = rng.normal(49.0, 1.2, n)
        press = rng.normal(315.0, 4.0, n)
        flow = rng.normal(18700.0, 300.0, n)
        vib = rng.normal(1.48, 0.08, n)
        rpm = rng.normal(1195.0, 15.0, n)
        valve = rng.normal(56.5, 3.0, n)
        power = rng.normal(15.4, 0.5, n)

        if label == "filter_restriction":
            press += rng.normal(95.0, 14.0, n)
            flow -= rng.normal(3200.0, 420.0, n)
            power += rng.normal(2.8, 0.45, n)
            rpm += rng.normal(65.0, 15.0, n)
        elif label == "fan_degradation":
            vib += rng.normal(4.2, 0.75, n)
            rpm -= rng.normal(190.0, 30.0, n)
            flow -= rng.normal(2400.0, 350.0, n)
            power += rng.normal(1.9, 0.4, n)
        elif label == "stuck_damper":
            flow -= rng.normal(4800.0, 500.0, n)
            press -= rng.normal(55.0, 10.0, n)
            temp += rng.normal(3.8, 0.7, n)
        elif label == "valve_malfunction":
            valve += rng.normal(32.0, 5.0, n)
            temp += rng.normal(5.2, 0.85, n)
            hum += rng.normal(8.5, 1.8, n)
        elif label == "coil_performance_issue":
            temp += rng.normal(4.6, 0.7, n)
            valve = np.clip(rng.normal(92.0, 4.0, n), 0, 100)
            hum += rng.normal(6.5, 1.5, n)
            power += rng.normal(1.4, 0.35, n)
        elif label == "sensor_malfunction":
            # Out-of-sync spike / impossible combination
            temp += rng.choice([-18.0, 34.0], size=n) + rng.normal(0.0, 2.0, n)
            vib += rng.normal(0.2, 0.1, n)

        return pd.DataFrame(
            {
                "temperature": temp,
                "humidity": np.clip(hum, 0.0, 100.0),
                "pressure": press,
                "airflow": np.clip(flow, 0.0, 100000.0),
                "vibration": np.clip(vib, 0.0, 50.0),
                "fan_speed": np.clip(rpm, 0.0, 5000.0),
                "valve_position": np.clip(valve, 0.0, 100.0),
                "energy_consumption": np.clip(power, 0.0, 2000.0),
                "label": label,
            }
        )

    # Deliberately imbalanced class counts to verify class-imbalance handling
    counts = {
        "normal": 360,
        "filter_restriction": 70,
        "fan_degradation": 55,
        "stuck_damper": 45,
        "valve_malfunction": 50,
        "coil_performance_issue": 45,
        "sensor_malfunction": 35,
    }
    frames = [_sample_class(lbl, n) for lbl, n in counts.items()]
    return pd.concat(frames, ignore_index=True).sample(frac=1.0, random_state=seed).reset_index(drop=True)


def _compute_classification_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_proba: np.ndarray,
    class_labels: list[str],
) -> dict[str, Any]:
    precision = float(precision_score(y_true, y_pred, average="weighted", zero_division=0))
    recall = float(recall_score(y_true, y_pred, average="weighted", zero_division=0))
    f1 = float(f1_score(y_true, y_pred, average="weighted", zero_division=0))
    cm = confusion_matrix(y_true, y_pred).tolist()

    pr_auc = None
    try:
        y_bin = label_binarize(y_true, classes=list(range(len(class_labels))))
        if y_bin.shape[1] == y_proba.shape[1]:
            pr_auc = round(float(average_precision_score(y_bin, y_proba, average="weighted")), 4)
    except Exception:
        pr_auc = None

    return {
        "evaluated_on_labeled_data": True,
        "precision_weighted": round(precision, 4),
        "recall_weighted": round(recall, 4),
        "f1_weighted": round(f1, 4),
        "pr_auc_weighted": pr_auc,
        "confusion_matrix": cm,
        "class_labels": class_labels,
        "support": int(len(y_true)),
    }


def _compute_class_centroids(X: pd.DataFrame, y_encoded: np.ndarray, classes: list[str]) -> dict[str, Any]:
    means = X.mean(axis=0).to_dict()
    stds = X.std(axis=0).replace(0, 1.0).to_dict()
    X_norm = (X - pd.Series(means)) / pd.Series(stds)

    centroids: dict[str, list[float]] = {}
    radii: dict[str, float] = {}
    for idx, cls in enumerate(classes):
        mask = y_encoded == idx
        if not np.any(mask):
            continue
        pts = X_norm.iloc[mask].to_numpy(dtype=float)
        center = pts.mean(axis=0)
        dists = np.linalg.norm(pts - center, axis=1)
        centroids[cls] = center.tolist()
        # 95th percentile distance defines in-distribution envelope for Module 07 open-set gating
        radii[cls] = float(np.percentile(dists, 95)) if len(dists) > 0 else 3.0

    return {
        "feature_means": {k: float(v) for k, v in means.items()},
        "feature_stds": {k: float(v) for k, v in stds.items()},
        "centroids": centroids,
        "p95_radii": radii,
    }


def train_and_register_baseline_models(db: Session, user_id: int | None = None) -> list[MLModelRegistry]:
    """Train baseline Isolation Forest, XGBoost classifier, and Random Forest companion if not yet registered."""
    existing = list(db.scalars(select(MLModelRegistry).where(MLModelRegistry.is_baseline.is_(True))).all())
    if len(existing) >= 3:
        return existing

    registry_dir = Path(settings.MODEL_REGISTRY_DIR)
    registry_dir.mkdir(parents=True, exist_ok=True)

    df = generate_hvac_reference_dataset(seed=42)
    X = df[CANONICAL_HVAC_FEATURES]
    y_raw = df["label"]

    normal_df = df[df["label"] == "normal"][CANONICAL_HVAC_FEATURES]
    abnormal_df = df[df["label"] != "normal"][CANONICAL_HVAC_FEATURES]

    registered: list[MLModelRegistry] = []

    # 1. Baseline Isolation Forest (Anomaly Detection)
    if not any(m.model_type == "isolation_forest" for m in existing):
        iso_train, iso_test_norm = train_test_split(normal_df, test_size=0.25, random_state=42)
        iso_model = IsolationForest(
            n_estimators=150,
            contamination=0.05,
            random_state=42,
        )
        iso_model.fit(iso_train)

        # Evaluate anomaly separation on held-out normal vs abnormal samples
        eval_X = pd.concat([iso_test_norm, abnormal_df.sample(n=90, random_state=42)], ignore_index=True)
        eval_y_true = np.array([0] * len(iso_test_norm) + [1] * 90)
        eval_preds = np.where(iso_model.predict(eval_X) == -1, 1, 0)
        raw_scores = -iso_model.decision_function(eval_X)  # higher = more anomalous
        pr_auc = float(average_precision_score(eval_y_true, raw_scores))

        iso_metrics = {
            "evaluated_on_labeled_data": True,
            "precision_weighted": round(float(precision_score(eval_y_true, eval_preds, zero_division=0)), 4),
            "recall_weighted": round(float(recall_score(eval_y_true, eval_preds, zero_division=0)), 4),
            "f1_weighted": round(float(f1_score(eval_y_true, eval_preds, zero_division=0)), 4),
            "pr_auc_weighted": round(pr_auc, 4),
            "confusion_matrix": confusion_matrix(eval_y_true, eval_preds).tolist(),
            "class_labels": ["normal", "abnormal"],
            "support": int(len(eval_y_true)),
        }

        iso_medians = {c: float(iso_train[c].median()) for c in CANONICAL_HVAC_FEATURES}
        iso_artifact = {
            "model": iso_model,
            "feature_names": CANONICAL_HVAC_FEATURES,
            "feature_medians": iso_medians,
            "score_min": float(np.min(iso_model.decision_function(iso_train))),
            "score_max": float(np.max(iso_model.decision_function(iso_train))),
            "background_sample": iso_train.sample(n=min(60, len(iso_train)), random_state=42).to_dict(orient="records"),
        }
        iso_path = registry_dir / f"baseline_isolation_forest_{uuid.uuid4().hex[:8]}.joblib"
        joblib.dump(iso_artifact, iso_path)

        m_iso = MLModelRegistry(
            name="HVAC-Baseline-IsolationForest",
            version="1.0.0",
            model_type="isolation_forest",
            equipment_category="AHU",
            task_type="anomaly_detection",
            artifact_path=str(iso_path),
            feature_names=CANONICAL_HVAC_FEATURES,
            class_labels=["normal", "abnormal"],
            training_metadata={
                "dataset_description": "Baseline AHU multi-sensor normal & fault reference dataset (n=660)",
                "train_samples": len(iso_train),
                "missing_feature_strategy": "median_imputation_from_training_distribution",
                "class_imbalance_strategy": "unsupervised_contamination_0.05",
            },
            evaluation_metrics=iso_metrics,
            is_baseline=True,
            is_active=True,
            trained_at=datetime.now(timezone.utc),
            created_by=user_id,
        )
        db.add(m_iso)
        registered.append(m_iso)

    # 2. Baseline XGBoost & 3. RandomForest Multi-Class Fault Classifiers (with class-imbalance handling)
    le = LabelEncoder()
    le.fit(HVAC_FAULT_CLASSES)
    y_enc = le.transform(y_raw)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y_enc, test_size=0.25, stratify=y_enc, random_state=42
    )
    sample_weights = compute_sample_weight(class_weight="balanced", y=y_train)
    medians = {c: float(X_train[c].median()) for c in CANONICAL_HVAC_FEATURES}
    open_set_stats = _compute_class_centroids(X_train, y_train, list(le.classes_))
    class_dist = pd.Series(y_raw).value_counts().to_dict()

    if not any(m.model_type == "xgboost_classifier" for m in existing):
        xgb_clf = XGBClassifier(
            n_estimators=120,
            max_depth=4,
            learning_rate=0.08,
            subsample=0.9,
            colsample_bytree=0.9,
            eval_metric="mlogloss",
            random_state=42,
        )
        xgb_clf.fit(X_train, y_train, sample_weight=sample_weights)
        y_pred = xgb_clf.predict(X_test)
        y_proba = xgb_clf.predict_proba(X_test)
        xgb_metrics = _compute_classification_metrics(y_test, y_pred, y_proba, list(le.classes_))

        xgb_artifact = {
            "model": xgb_clf,
            "label_encoder": le,
            "feature_names": CANONICAL_HVAC_FEATURES,
            "feature_medians": medians,
            "open_set_stats": open_set_stats,
            "background_sample": X_train.sample(n=min(60, len(X_train)), random_state=42).to_dict(orient="records"),
        }
        xgb_path = registry_dir / f"baseline_xgboost_clf_{uuid.uuid4().hex[:8]}.joblib"
        joblib.dump(xgb_artifact, xgb_path)

        m_xgb = MLModelRegistry(
            name="HVAC-Baseline-XGBoost-Classifier",
            version="1.0.0",
            model_type="xgboost_classifier",
            equipment_category="AHU",
            task_type="fault_classification",
            artifact_path=str(xgb_path),
            feature_names=CANONICAL_HVAC_FEATURES,
            class_labels=list(le.classes_),
            training_metadata={
                "dataset_description": "Stratified imbalanced AHU fault dataset across 7 operational/fault classes",
                "train_samples": int(len(X_train)),
                "test_samples": int(len(X_test)),
                "class_distribution": class_dist,
                "class_imbalance_strategy": "balanced_inverse_frequency_sample_weights",
                "missing_feature_strategy": "median_imputation_from_training_distribution",
            },
            evaluation_metrics=xgb_metrics,
            is_baseline=True,
            is_active=True,
            trained_at=datetime.now(timezone.utc),
            created_by=user_id,
        )
        db.add(m_xgb)
        registered.append(m_xgb)

    if not any(m.model_type == "random_forest_classifier" for m in existing):
        rf_clf = RandomForestClassifier(
            n_estimators=140,
            max_depth=8,
            class_weight="balanced",
            random_state=42,
        )
        rf_clf.fit(X_train, y_train)
        y_pred_rf = rf_clf.predict(X_test)
        y_proba_rf = rf_clf.predict_proba(X_test)
        rf_metrics = _compute_classification_metrics(y_test, y_pred_rf, y_proba_rf, list(le.classes_))

        rf_artifact = {
            "model": rf_clf,
            "label_encoder": le,
            "feature_names": CANONICAL_HVAC_FEATURES,
            "feature_medians": medians,
            "open_set_stats": open_set_stats,
            "background_sample": X_train.sample(n=min(60, len(X_train)), random_state=42).to_dict(orient="records"),
        }
        rf_path = registry_dir / f"baseline_rf_clf_{uuid.uuid4().hex[:8]}.joblib"
        joblib.dump(rf_artifact, rf_path)

        m_rf = MLModelRegistry(
            name="HVAC-Baseline-RandomForest-Classifier",
            version="1.0.0",
            model_type="random_forest_classifier",
            equipment_category="AHU",
            task_type="fault_classification",
            artifact_path=str(rf_path),
            feature_names=CANONICAL_HVAC_FEATURES,
            class_labels=list(le.classes_),
            training_metadata={
                "dataset_description": "Stratified imbalanced AHU fault dataset (RandomForest companion for disagreement checks)",
                "train_samples": int(len(X_train)),
                "test_samples": int(len(X_test)),
                "class_distribution": class_dist,
                "class_imbalance_strategy": "sklearn_balanced_class_weight",
                "missing_feature_strategy": "median_imputation_from_training_distribution",
            },
            evaluation_metrics=rf_metrics,
            is_baseline=True,
            is_active=True,
            trained_at=datetime.now(timezone.utc),
            created_by=user_id,
        )
        db.add(m_rf)
        registered.append(m_rf)

    db.commit()
    for item in registered:
        db.refresh(item)
    return registered


if __name__ == "__main__":
    from app.core.database import Base, SessionLocal, engine
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        models = train_and_register_baseline_models(session)
        for m in models:
            print(f"Registered {m.name} v{m.version}: metrics={m.evaluation_metrics}")
    finally:
        session.close()
