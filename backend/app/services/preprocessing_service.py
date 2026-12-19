import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.ingestion import SensorReading, SensorUpload
from app.models.preprocessing import (
    EquipmentFeatureSummary,
    PreprocessingPipeline,
    PreprocessingRun,
)
from app.models.quality import CleanedSensorReading, QualityReport
from app.schemas.preprocessing import (
    ExecutePreprocessingRequest,
    FeaturePreviewResponse,
    PreprocessingPipelineCreate,
)
from app.services import quality_service


def _normalize_resample_rule(rule: Optional[str]) -> Optional[str]:
    if not rule:
        return None
    cleaned = rule.strip()
    if not cleaned:
        return None
    # Pandas 3.x frequency alias normalization (e.g., 1H -> 1h, 5T -> 5min)
    cleaned = re.sub(r"(\d+)\s*H$", r"\1h", cleaned)
    cleaned = re.sub(r"(\d+)\s*T$", r"\1min", cleaned)
    cleaned = re.sub(r"(\d+)\s*S$", r"\1s", cleaned)
    return cleaned


def _safe_col_prefix(sensor_name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_]+", "_", sensor_name.strip().lower()).strip("_")


def create_pipeline(
    db: Session,
    payload: PreprocessingPipelineCreate,
    user_id: int,
) -> PreprocessingPipeline:
    existing = db.scalar(
        select(PreprocessingPipeline).where(PreprocessingPipeline.name == payload.name.strip())
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A preprocessing pipeline named '{payload.name}' already exists.",
        )

    pipeline = PreprocessingPipeline(
        name=payload.name.strip(),
        equipment_id=payload.equipment_id,
        description=payload.description,
        config=payload.config.model_dump(),
        fitted_params=None,
        feature_names=[],
        created_by=user_id,
    )
    db.add(pipeline)
    db.commit()
    db.refresh(pipeline)
    return pipeline


def _load_source_dataframe(
    db: Session,
    upload: SensorUpload,
    use_cleaned_data: bool,
) -> tuple[pd.DataFrame, Optional[QualityReport]]:
    latest_report = db.scalar(
        select(QualityReport)
        .where(QualityReport.upload_id == upload.id)
        .order_by(QualityReport.analyzed_at.desc())
        .limit(1)
    )

    if use_cleaned_data and latest_report is not None:
        cleaned_rows = list(
            db.scalars(
                select(CleanedSensorReading)
                .where(CleanedSensorReading.report_id == latest_report.id)
                .order_by(CleanedSensorReading.timestamp.asc())
            ).all()
        )
        if cleaned_rows:
            records = [
                {
                    "timestamp": r.timestamp,
                    "sensor_name": r.sensor_name,
                    "value": r.cleaned_value,
                }
                for r in cleaned_rows
            ]
            df_long = pd.DataFrame(records)
            return df_long, latest_report

    # Fallback: retrieve validated records from Module 03 (never modifies original rows)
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
    if not valid_rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No validated sensor records available for this upload.",
        )

    records = [
        {
            "timestamp": r.timestamp,
            "sensor_name": r.sensor_name,
            "value": r.numeric_value,
        }
        for r in valid_rows
    ]
    return pd.DataFrame(records), latest_report


def _fit_or_apply_scaler(
    features_df: pd.DataFrame,
    numeric_cols: list[str],
    scaling_method: str,
    mode: str,
    existing_fitted: Optional[dict[str, Any]],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    scaled_df = features_df.copy()
    if scaling_method == "none":
        return scaled_df, {"scaling_method": "none", "stats": {}}

    if mode == "inference":
        if not existing_fitted or existing_fitted.get("scaling_method") != scaling_method:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Pipeline has not been fitted in 'train' mode with this scaling configuration. Run mode='train' before mode='inference'.",
            )
        stats = existing_fitted["stats"]
        for col in numeric_cols:
            if col not in scaled_df.columns or col not in stats:
                continue
            p = stats[col]
            if scaling_method == "standard":
                denom = p["std"] if p["std"] > 1e-9 else 1.0
                scaled_df[col] = (scaled_df[col] - p["mean"]) / denom
            elif scaling_method == "minmax":
                denom = (p["max"] - p["min"]) if (p["max"] - p["min"]) > 1e-9 else 1.0
                scaled_df[col] = (scaled_df[col] - p["min"]) / denom
            elif scaling_method == "robust":
                denom = p["iqr"] if p["iqr"] > 1e-9 else 1.0
                scaled_df[col] = (scaled_df[col] - p["median"]) / denom
        return scaled_df, existing_fitted

    # mode == "train": fit statistics strictly on current training frame
    stats: dict[str, Any] = {}
    for col in numeric_cols:
        series = scaled_df[col].astype(float)
        if scaling_method == "standard":
            mean_v = float(series.mean())
            std_v = float(series.std(ddof=0))
            denom = std_v if std_v > 1e-9 else 1.0
            scaled_df[col] = (series - mean_v) / denom
            stats[col] = {"mean": mean_v, "std": std_v}
        elif scaling_method == "minmax":
            min_v = float(series.min())
            max_v = float(series.max())
            denom = (max_v - min_v) if (max_v - min_v) > 1e-9 else 1.0
            scaled_df[col] = (series - min_v) / denom
            stats[col] = {"min": min_v, "max": max_v}
        elif scaling_method == "robust":
            med_v = float(series.median())
            q1 = float(series.quantile(0.25))
            q3 = float(series.quantile(0.75))
            iqr_v = q3 - q1
            denom = iqr_v if iqr_v > 1e-9 else 1.0
            scaled_df[col] = (series - med_v) / denom
            stats[col] = {"median": med_v, "iqr": iqr_v}

    return scaled_df, {"scaling_method": scaling_method, "stats": stats}


def run_preprocessing_pipeline(
    db: Session,
    payload: ExecutePreprocessingRequest,
    user_id: int,
) -> PreprocessingRun:
    pipeline = db.get(PreprocessingPipeline, payload.pipeline_id)
    if not pipeline:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preprocessing pipeline not found.")

    upload = db.get(SensorUpload, payload.upload_id)
    if not upload:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sensor upload not found.")

    cfg = pipeline.config
    use_cleaned = bool(cfg.get("use_cleaned_data", True))
    min_q = float(cfg.get("min_quality_score", 40.0))

    df_long, quality_report = _load_source_dataframe(db, upload, use_cleaned_data=use_cleaned)
    quality_score = quality_report.overall_score if quality_report else None

    if payload.enforce_quality_gate and quality_report is not None and quality_report.overall_score < min_q:
        blocked_run = PreprocessingRun(
            pipeline_id=pipeline.id,
            upload_id=upload.id,
            equipment_id=upload.equipment_id,
            quality_report_id=quality_report.id,
            mode=payload.mode,
            status="blocked_low_quality",
            input_rows=len(df_long),
            output_rows=0,
            feature_count=0,
            quality_score_at_run=quality_score,
            feature_metadata=[],
            leakage_check_passed=True,
            leakage_check_details={
                "blocked_reason": f"Quality score {quality_report.overall_score} is below minimum gate {min_q}."
            },
            created_by=user_id,
        )
        db.add(blocked_run)
        db.commit()
        db.refresh(blocked_run)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Preprocessing blocked by quality gate: dataset score {quality_report.overall_score}/100 is below pipeline minimum {min_q}.",
        )

    # Pivot long -> wide time-series indexed by ascending timestamp
    df_long["timestamp"] = pd.to_datetime(df_long["timestamp"], utc=True)
    df_wide = df_long.pivot_table(
        index="timestamp",
        columns="sensor_name",
        values="value",
        aggfunc="mean",
    )
    df_wide = df_wide.sort_index(ascending=True)
    input_rows = len(df_wide)

    # Verify strict monotonic increasing timestamps (time-order preservation)
    is_monotonic = bool(df_wide.index.is_monotonic_increasing)

    # Resampling & time-window aggregation
    resample_rule = _normalize_resample_rule(cfg.get("resample_rule"))
    agg_method = cfg.get("aggregation_method", "mean")
    if resample_rule:
        resampler = df_wide.resample(resample_rule)
        if agg_method == "median":
            df_wide = resampler.median()
        elif agg_method == "max":
            df_wide = resampler.max()
        elif agg_method == "min":
            df_wide = resampler.min()
        else:
            df_wide = resampler.mean()

    # Causal missing value handling (NO bfill to prevent future data leakage!)
    missing_strategy = cfg.get("missing_value_strategy", "ffill")
    if missing_strategy == "ffill":
        df_wide = df_wide.ffill()
        # Any leading NaNs at t=0 filled with first valid causal/fallback zero or dropped
        df_wide = df_wide.dropna(how="any")
    elif missing_strategy == "median":
        if payload.mode == "inference" and pipeline.fitted_params and "impute_values" in pipeline.fitted_params:
            df_wide = df_wide.fillna(pipeline.fitted_params["impute_values"])
        else:
            df_wide = df_wide.fillna(df_wide.median(numeric_only=True))
    elif missing_strategy == "mean":
        if payload.mode == "inference" and pipeline.fitted_params and "impute_values" in pipeline.fitted_params:
            df_wide = df_wide.fillna(pipeline.fitted_params["impute_values"])
        else:
            df_wide = df_wide.fillna(df_wide.mean(numeric_only=True))
    elif missing_strategy == "zero":
        df_wide = df_wide.fillna(0.0)
    elif missing_strategy == "drop":
        df_wide = df_wide.dropna(how="any")

    if df_wide.empty:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No rows remain after resampling and missing-value handling.",
        )

    impute_values_for_train = {
        str(col): float(df_wide[col].median()) for col in df_wide.columns if not df_wide[col].dropna().empty
    }

    # Generate causal HVAC time-series features
    feature_frames: dict[str, pd.Series] = {}
    feature_categories: dict[str, tuple[str, str]] = {}

    rolling_windows = [int(w) for w in cfg.get("rolling_windows", [3, 6]) if int(w) >= 2]
    include_roc = bool(cfg.get("include_rate_of_change", True))
    include_time = bool(cfg.get("include_time_features", True))

    # Time delta in minutes for rate-of-change
    dt_minutes = df_wide.index.to_series().diff().dt.total_seconds().div(60.0).replace(0, np.nan)

    for raw_col in df_wide.columns:
        col_name = str(raw_col)
        prefix = _safe_col_prefix(col_name)
        s = df_wide[raw_col].astype(float)

        feature_frames[f"{prefix}_value"] = s
        feature_categories[f"{prefix}_value"] = (col_name, "base")

        for w in rolling_windows:
            # Strictly causal rolling windows (center=False)
            roll = s.rolling(window=w, min_periods=1, center=False)
            feature_frames[f"{prefix}_roll_mean_{w}"] = roll.mean()
            feature_categories[f"{prefix}_roll_mean_{w}"] = (col_name, "rolling_mean")

            feature_frames[f"{prefix}_roll_std_{w}"] = roll.std(ddof=0).fillna(0.0)
            feature_categories[f"{prefix}_roll_std_{w}"] = (col_name, "rolling_std")

            feature_frames[f"{prefix}_roll_min_{w}"] = roll.min()
            feature_categories[f"{prefix}_roll_min_{w}"] = (col_name, "rolling_min")

            feature_frames[f"{prefix}_roll_max_{w}"] = roll.max()
            feature_categories[f"{prefix}_roll_max_{w}"] = (col_name, "rolling_max")

        if include_roc:
            delta = s.diff().fillna(0.0)
            feature_frames[f"{prefix}_delta"] = delta
            feature_categories[f"{prefix}_delta"] = (col_name, "rate_of_change")

            roc_per_min = (s.diff() / dt_minutes).replace([np.inf, -np.inf], np.nan).fillna(0.0)
            feature_frames[f"{prefix}_roc_per_min"] = roc_per_min
            feature_categories[f"{prefix}_roc_per_min"] = (col_name, "rate_of_change")

    if include_time:
        idx_series = df_wide.index
        hours = idx_series.hour + idx_series.minute / 60.0
        feature_frames["time_hour_of_day"] = pd.Series(idx_series.hour, index=idx_series, dtype=float)
        feature_categories["time_hour_of_day"] = ("timestamp", "time_feature")

        feature_frames["time_day_of_week"] = pd.Series(idx_series.day_of_week, index=idx_series, dtype=float)
        feature_categories["time_day_of_week"] = ("timestamp", "time_feature")

        feature_frames["time_is_weekend"] = pd.Series(
            (idx_series.day_of_week >= 5).astype(float), index=idx_series, dtype=float
        )
        feature_categories["time_is_weekend"] = ("timestamp", "time_feature")

        feature_frames["time_hour_sin"] = pd.Series(np.sin(2 * np.pi * hours / 24.0), index=idx_series)
        feature_categories["time_hour_sin"] = ("timestamp", "time_feature")

        feature_frames["time_hour_cos"] = pd.Series(np.cos(2 * np.pi * hours / 24.0), index=idx_series)
        feature_categories["time_hour_cos"] = ("timestamp", "time_feature")

    features_df = pd.DataFrame(feature_frames, index=df_wide.index)

    # Enforce consistent feature column order in inference mode
    if payload.mode == "inference" and pipeline.feature_names:
        missing_expected = [f for f in pipeline.feature_names if f not in features_df.columns]
        if missing_expected:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Inference dataset is missing features expected by pipeline '{pipeline.name}': {missing_expected[:5]}",
            )
        features_df = features_df[pipeline.feature_names]

    feature_cols = list(features_df.columns)
    scaling_method = cfg.get("scaling_method", "standard")
    scaled_df, fitted_scaler = _fit_or_apply_scaler(
        features_df=features_df,
        numeric_cols=feature_cols,
        scaling_method=scaling_method,
        mode=payload.mode,
        existing_fitted=pipeline.fitted_params,
    )

    if payload.mode == "train":
        fitted_scaler["impute_values"] = impute_values_for_train
        pipeline.fitted_params = fitted_scaler
        pipeline.feature_names = feature_cols

    # Collect feature metadata (pre- and post-scaling summary)
    feature_metadata: list[dict[str, Any]] = []
    for col in feature_cols:
        source_sensor, category = feature_categories.get(col, ("unknown", "engineered"))
        col_series = scaled_df[col].astype(float)
        raw_series = features_df[col].astype(float)
        feature_metadata.append(
            {
                "name": col,
                "source_sensor": source_sensor,
                "category": category,
                "null_count": int(col_series.isna().sum()),
                "raw_mean": round(float(raw_series.mean()), 4),
                "raw_std": round(float(raw_series.std(ddof=0)), 4),
                "scaled_mean": round(float(col_series.mean()), 4),
                "scaled_std": round(float(col_series.std(ddof=0)), 4),
                "scaled_min": round(float(col_series.min()), 4),
                "scaled_max": round(float(col_series.max()), 4),
            }
        )

    # Save engineered matrix to processed storage (original records NEVER modified)
    processed_dir = Path(settings.PROCESSED_DIR)
    processed_dir.mkdir(parents=True, exist_ok=True)
    out_filename = f"pipeline_{pipeline.id}_upload_{upload.id}_{payload.mode}_{int(datetime.now(timezone.utc).timestamp())}.csv"
    out_path = processed_dir / out_filename
    export_df = scaled_df.copy()
    export_df.insert(0, "timestamp", export_df.index.map(lambda ts: ts.isoformat()))
    export_df.to_csv(out_path, index=False)

    leakage_details = {
        "time_order_monotonic": is_monotonic,
        "causal_rolling_center_false": True,
        "causal_missing_value_strategy": missing_strategy,
        "scaler_fit_policy": "fitted_on_train_only" if payload.mode == "train" else "reused_saved_train_scaler_no_refit",
        "original_records_mutated": False,
    }

    run = PreprocessingRun(
        pipeline_id=pipeline.id,
        upload_id=upload.id,
        equipment_id=upload.equipment_id,
        quality_report_id=quality_report.id if quality_report else None,
        mode=payload.mode,
        status="completed",
        input_rows=input_rows,
        output_rows=len(scaled_df),
        feature_count=len(feature_cols),
        quality_score_at_run=quality_score,
        feature_metadata=feature_metadata,
        leakage_check_passed=is_monotonic,
        leakage_check_details=leakage_details,
        output_filepath=str(out_path),
        created_by=user_id,
    )
    db.add(run)
    db.flush()

    # Upsert latest equipment feature summary
    top_features = sorted(
        feature_metadata,
        key=lambda f: abs(f.get("raw_std", 0.0)),
        reverse=True,
    )[:10]

    eq_summary = db.scalar(
        select(EquipmentFeatureSummary).where(
            EquipmentFeatureSummary.equipment_id == upload.equipment_id
        )
    )
    time_start = df_wide.index.min().to_pydatetime()
    time_end = df_wide.index.max().to_pydatetime()
    summary_stats = {
        "pipeline_name": pipeline.name,
        "mode": payload.mode,
        "scaling_method": scaling_method,
        "resample_rule": resample_rule,
        "quality_score_at_run": quality_score,
        "base_sensors": len(df_wide.columns),
    }

    if eq_summary:
        eq_summary.run_id = run.id
        eq_summary.feature_count = len(feature_cols)
        eq_summary.sample_count = len(scaled_df)
        eq_summary.time_range_start = time_start
        eq_summary.time_range_end = time_end
        eq_summary.top_features = top_features
        eq_summary.summary_stats = summary_stats
    else:
        db.add(
            EquipmentFeatureSummary(
                equipment_id=upload.equipment_id,
                run_id=run.id,
                feature_count=len(feature_cols),
                sample_count=len(scaled_df),
                time_range_start=time_start,
                time_range_end=time_end,
                top_features=top_features,
                summary_stats=summary_stats,
            )
        )

    db.commit()
    db.refresh(run)
    return run


def preview_run_features(db: Session, run_id: int, limit: int = 30) -> FeaturePreviewResponse:
    run = db.get(PreprocessingRun, run_id)
    if not run or not run.output_filepath:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preprocessing run output not found.")
    path = Path(run.output_filepath)
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Processed feature file not found on disk.")

    df = pd.read_csv(path)
    total_rows = len(df)
    head_df = df.head(limit)
    # Replace NaN with None for clean JSON serialization
    rows: list[dict[str, Any]] = []
    for record in head_df.to_dict(orient="records"):
        clean_rec: dict[str, Any] = {}
        for k, v in record.items():
            if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
                clean_rec[k] = None
            elif isinstance(v, float):
                clean_rec[k] = round(v, 4)
            else:
                clean_rec[k] = v
        rows.append(clean_rec)

    return FeaturePreviewResponse(
        run_id=run.id,
        columns=list(df.columns),
        rows=rows,
        total_rows=total_rows,
    )
