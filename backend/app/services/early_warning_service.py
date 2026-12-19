from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.early_warning import EarlyWarningAlert, EarlyWarningConfig
from app.models.equipment import Equipment
from app.models.fault_detection import FaultDetectionRun
from app.models.forecasting import SensorForecastRun
from app.models.quality import QualityReport
from app.schemas.early_warning import (
    EarlyWarningAlertOut,
    EarlyWarningConfigUpdate,
    EvaluateEarlyWarningRequest,
)
from app.services import gemini_service, governance_service


def ensure_default_early_warning_config(db: Session) -> EarlyWarningConfig:
    cfg = db.scalar(select(EarlyWarningConfig).where(EarlyWarningConfig.equipment_id.is_(None)))
    if cfg:
        return cfg
    cfg = EarlyWarningConfig(equipment_id=None, criticality="medium")
    db.add(cfg)
    db.commit()
    db.refresh(cfg)
    return cfg


def upsert_early_warning_config(
    db: Session,
    payload: EarlyWarningConfigUpdate,
    user_id: int,
) -> EarlyWarningConfig:
    ensure_default_early_warning_config(db)
    stmt = select(EarlyWarningConfig)
    if payload.equipment_id is None:
        stmt = stmt.where(EarlyWarningConfig.equipment_id.is_(None))
    else:
        stmt = stmt.where(EarlyWarningConfig.equipment_id == payload.equipment_id)
    cfg = db.scalar(stmt)
    if cfg:
        for k, v in payload.model_dump().items():
            setattr(cfg, k, v)
        cfg.updated_by = user_id
    else:
        cfg = EarlyWarningConfig(**payload.model_dump(), updated_by=user_id)
        db.add(cfg)
    db.commit()
    db.refresh(cfg)
    return cfg


def evaluate_early_warning(
    db: Session,
    payload: EvaluateEarlyWarningRequest,
    user_id: int,
) -> EarlyWarningAlertOut:
    eq = db.get(Equipment, payload.equipment_id)
    if not eq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    default_cfg = ensure_default_early_warning_config(db)
    cfg = (
        db.scalar(select(EarlyWarningConfig).where(EarlyWarningConfig.equipment_id == eq.id))
        or default_cfg
    )

    recent_runs = list(
        db.scalars(
            select(FaultDetectionRun)
            .where(FaultDetectionRun.equipment_id == eq.id)
            .order_by(FaultDetectionRun.created_at.desc())
            .limit(5)
        ).all()
    )
    latest_run = recent_runs[0] if recent_runs else None
    latest_fc = db.scalar(
        select(SensorForecastRun)
        .where(SensorForecastRun.equipment_id == eq.id)
        .order_by(SensorForecastRun.created_at.desc())
        .limit(1)
    )
    latest_q = db.scalar(
        select(QualityReport)
        .where(QualityReport.equipment_id == eq.id)
        .order_by(QualityReport.analyzed_at.desc())
        .limit(1)
    )

    evidence: list[str] = []
    anomaly_rate = float(latest_run.summary.get("anomaly_rate", 0.0)) if latest_run else 0.0
    repeated_abnormal_runs = sum(1 for r in recent_runs if r.anomaly_count > 0)
    slope_abs = abs(float(latest_fc.degradation_slope_per_hour)) if latest_fc else 0.0

    if latest_run:
        evidence.append(
            f"Latest detection run #{latest_run.id}: {latest_run.anomaly_count}/{latest_run.total_samples} anomalies ({anomaly_rate*100:.1f}%)."
        )
    if repeated_abnormal_runs >= cfg.repeated_anomaly_window_count:
        evidence.append(
            f"Repeated anomalies observed across {repeated_abnormal_runs} recent detection window(s)."
        )
    if latest_fc and latest_fc.risk_trend in {"watch", "increasing_risk"}:
        evidence.append(
            f"Forecast trend on '{latest_fc.target_sensor}' is '{latest_fc.risk_trend}' (slope {latest_fc.degradation_slope_per_hour}/hr)."
        )
    if latest_q and latest_q.overall_score < 70.0:
        evidence.append(
            f"Data quality score is {latest_q.overall_score}/100 (Grade {latest_q.trust_grade}); verify sensor trust."
        )

    # Criticality escalates sensitivity for high/critical assets
    crit_boost = 1.0 if cfg.criticality in {"low", "medium"} else 0.75

    if (
        anomaly_rate >= cfg.critical_anomaly_rate * crit_boost
        or (repeated_abnormal_runs >= cfg.repeated_anomaly_window_count and cfg.criticality == "critical")
        or (latest_run and latest_run.fault_prediction_count >= 3 and cfg.criticality in {"high", "critical"})
    ):
        level = "CRITICAL"
        esc = 3
        abnormality = "Significant evidence of persistent abnormal operating condition on critical/monitored asset."
        action = "Recommend urgent inspection by qualified maintenance personnel and verify sensor health."
    elif (
        anomaly_rate >= cfg.warning_anomaly_rate * crit_boost
        or repeated_abnormal_runs >= 2
        or (latest_fc and latest_fc.risk_trend == "increasing_risk")
    ):
        level = "WARNING"
        esc = 2
        abnormality = "Persistent abnormal operating conditions or rising degradation trend detected."
        action = "Recommend scheduling an inspection and running AI Failure Investigation Agent."
    elif (
        anomaly_rate >= cfg.attention_anomaly_rate * crit_boost
        or slope_abs >= cfg.trend_slope_threshold
        or (latest_fc and latest_fc.risk_trend == "watch")
    ):
        level = "ATTENTION"
        esc = 1
        abnormality = "Unusual sensor trends or minor anomaly activity detected."
        action = "Recommend further investigation and continued telemetry review."
    else:
        level = "NORMAL"
        esc = 0
        abnormality = "Equipment operating within configured monitoring thresholds."
        action = "Continue normal monitoring."
        if not evidence:
            evidence.append("No elevated anomaly rates or increasing-risk forecast trends observed.")

    gemini_res = gemini_service.run_gemini_task(
        "early_warning",
        {
            "equipment_asset_id": eq.asset_id,
            "equipment_name": eq.name,
            "warning_level": level,
            "criticality": cfg.criticality,
            "detected_abnormality": abnormality,
            "supporting_evidence": evidence,
        },
    )
    if gemini_res.get("used_gemini") and isinstance(gemini_res.get("analysis"), dict):
        ai = gemini_res["analysis"]
        if ai.get("alert_explanation"):
            evidence.append(f"[Gemini {gemini_res.get('model')}] {ai['alert_explanation']}")
        if ai.get("recommended_operator_action"):
            action = str(ai["recommended_operator_action"])

    alert = EarlyWarningAlert(
        equipment_id=eq.id,
        warning_level=level,
        detected_abnormality=abnormality,
        supporting_evidence=evidence,
        recommended_action=action,
        alert_status="escalated" if level in {"WARNING", "CRITICAL"} else "active",
        escalation_level=esc,
        detected_at=datetime.now(timezone.utc),
    )
    db.add(alert)

    if level in {"WARNING", "CRITICAL"}:
        governance_service.create_notification(
            db,
            category="early_warning",
            severity="critical" if level == "CRITICAL" else "warning",
            title=f"[{level}] Early Warning — {eq.asset_id}",
            message=f"{abnormality} {action}",
            equipment_id=eq.id,
            link_path="/early-warnings",
        )
        governance_service.record_audit_log(
            db,
            module="early_warning",
            action=f"alert_{level.lower()}",
            entity_type="early_warning_alert",
            entity_id=eq.asset_id,
            actor_user_id=user_id,
            details={"level": level, "escalation_level": esc},
        )

    db.commit()
    db.refresh(alert)
    return _to_out(alert, eq)


def acknowledge_alert(db: Session, alert_id: int, user_id: int) -> EarlyWarningAlertOut:
    alert = db.get(EarlyWarningAlert, alert_id)
    if not alert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
    alert.alert_status = "acknowledged"
    alert.acknowledged_by = user_id
    alert.acknowledged_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)
    eq = db.get(Equipment, alert.equipment_id)
    return _to_out(alert, eq)


def _to_out(alert: EarlyWarningAlert, eq: Optional[Equipment]) -> EarlyWarningAlertOut:
    return EarlyWarningAlertOut(
        id=alert.id,
        equipment_id=alert.equipment_id,
        equipment_name=eq.name if eq else None,
        warning_level=alert.warning_level,
        detected_abnormality=alert.detected_abnormality,
        supporting_evidence=alert.supporting_evidence,
        recommended_action=alert.recommended_action,
        alert_status=alert.alert_status,
        escalation_level=alert.escalation_level,
        acknowledged_by=alert.acknowledged_by,
        acknowledged_at=alert.acknowledged_at,
        detected_at=alert.detected_at,
        created_at=alert.created_at,
    )
