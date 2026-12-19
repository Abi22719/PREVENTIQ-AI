from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.copilot import TechnicalDocument
from app.models.early_warning import EarlyWarningAlert
from app.models.energy_carbon import EnergyCarbonRecord
from app.models.equipment import Equipment
from app.models.ingestion import SensorReading
from app.models.investigation_agent import FailureInvestigationReport
from app.models.sensor_diagnostics import SensorDiagnosticAssessment
from app.schemas.gemini import GeminiAnalysisOut, GeminiAnalyzeRequest, GeminiStatusOut
from app.services import (
    copilot_service,
    gemini_service,
    governance_service,
    health_history_service,
)


router = APIRouter(prefix="/gemini", tags=["Google Gemini AI Engine"])


@router.get("/status", response_model=GeminiStatusOut)
def gemini_engine_status(_user: User = Depends(get_current_user)):
    return gemini_service.get_gemini_status()


@router.post("/analyze", response_model=GeminiAnalysisOut)
def run_gemini_analysis(
    payload: GeminiAnalyzeRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    context: dict = {"requested_task": payload.task, **payload.extra_context}

    if payload.equipment_id is not None:
        eq = db.get(Equipment, payload.equipment_id)
        if not eq:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")
        context["equipment"] = {
            "id": eq.id,
            "asset_id": eq.asset_id,
            "name": eq.name,
            "category": eq.category,
            "manufacturer": eq.manufacturer,
            "model": eq.model,
            "location": eq.location,
            "operating_status": eq.operating_status,
        }

        if payload.task in {"investigation_agent", "investigation_report"}:
            rep = db.scalar(
                select(FailureInvestigationReport)
                .where(FailureInvestigationReport.equipment_id == eq.id)
                .order_by(desc(FailureInvestigationReport.created_at))
            )
            if rep:
                context["latest_investigation"] = {
                    "detected_abnormality": rep.detected_abnormality,
                    "abnormal_readings": rep.abnormal_readings,
                    "possible_causes": rep.possible_causes,
                    "missing_evidence": rep.missing_evidence,
                    "confidence_label": rep.investigation_confidence_label,
                    "confidence_score": rep.investigation_confidence_score,
                }
            context["history"] = health_history_service.retrieve_relevant_history(db, eq.id).model_dump()

        elif payload.task == "energy_carbon":
            rec = db.scalar(
                select(EnergyCarbonRecord)
                .where(EnergyCarbonRecord.equipment_id == eq.id)
                .order_by(desc(EnergyCarbonRecord.created_at))
            )
            if rec:
                context["energy_carbon"] = {
                    "period_granularity": rec.period_granularity,
                    "total_energy_kwh": rec.total_energy_kwh,
                    "baseline_expected_kwh": rec.baseline_expected_kwh,
                    "estimated_wastage_kwh": rec.estimated_wastage_kwh,
                    "estimated_carbon_kg_co2e": rec.estimated_carbon_kg_co2e,
                    "efficiency_score_pct": rec.efficiency_score_pct,
                    "potential_savings_kwh": rec.potential_savings_kwh,
                    "emission_factor_used": rec.emission_factor_used,
                    "emission_factor_source": rec.emission_factor_source,
                    "assumptions": rec.assumptions,
                }

        elif payload.task == "sensor_diagnostics":
            rows = list(
                db.scalars(
                    select(SensorDiagnosticAssessment)
                    .where(SensorDiagnosticAssessment.equipment_id == eq.id)
                    .order_by(desc(SensorDiagnosticAssessment.created_at))
                    .limit(10)
                ).all()
            )
            context["sensor_assessments"] = [
                {
                    "sensor_name": r.sensor_name,
                    "sensor_type": r.sensor_type,
                    "sensor_status": r.sensor_status,
                    "equipment_status": r.equipment_status,
                    "failure_classification": r.failure_classification,
                    "detected_issue": r.detected_issue,
                    "supporting_evidence": r.supporting_evidence,
                }
                for r in rows
            ]

        elif payload.task == "health_history":
            context["health_history"] = health_history_service.retrieve_relevant_history(db, eq.id).model_dump()

        elif payload.task == "early_warning":
            al = db.scalar(
                select(EarlyWarningAlert)
                .where(EarlyWarningAlert.equipment_id == eq.id)
                .order_by(desc(EarlyWarningAlert.created_at))
            )
            if al:
                context["latest_alert"] = {
                    "warning_level": al.warning_level,
                    "detected_abnormality": al.detected_abnormality,
                    "supporting_evidence": al.supporting_evidence,
                    "recommended_action": al.recommended_action,
                    "escalation_level": al.escalation_level,
                }

        elif payload.task == "copilot":
            copilot_service.ensure_approved_technical_docs(db)
            readings = list(
                db.scalars(
                    select(SensorReading)
                    .where(SensorReading.equipment_id == eq.id, SensorReading.is_valid.is_(True))
                    .order_by(desc(SensorReading.timestamp))
                    .limit(20)
                ).all()
            )
            docs = list(
                db.scalars(select(TechnicalDocument).where(TechnicalDocument.is_approved.is_(True))).all()
            )
            context["question"] = payload.question or "Summarize current equipment condition and recommended steps."
            context["latest_readings"] = [
                {
                    "sensor_name": r.sensor_name,
                    "sensor_type": r.sensor_type,
                    "value": r.numeric_value,
                    "unit": r.unit,
                    "timestamp": r.timestamp.isoformat() if r.timestamp else None,
                }
                for r in readings
            ]
            context["history"] = health_history_service.retrieve_relevant_history(db, eq.id).model_dump()
            context["approved_docs"] = [
                {
                    "doc_code": d.doc_code,
                    "title": d.title,
                    "section_title": d.section_title,
                    "content": d.content,
                    "inspection_steps": d.inspection_steps,
                }
                for d in docs
            ]

    res = gemini_service.run_gemini_task(payload.task, context)
    governance_service.record_audit_log(
        db,
        module="gemini",
        action=f"gemini_{payload.task}",
        entity_type="equipment",
        entity_id=str(payload.equipment_id or "fleet"),
        actor_user_id=current_user.id,
        details={"used_gemini": res["used_gemini"], "model": res["model"], "error_code": res.get("error_code")},
        commit=True,
    )
    return GeminiAnalysisOut(
        **res,
        grounding_notice=(
            "Generated by Google Gemini (@google/genai) strictly from backend telemetry, calculations, history, and approved SOPs."
            if res["used_gemini"]
            else "Fallback deterministic intelligence returned because Gemini was unavailable or blocked."
        ),
    )
