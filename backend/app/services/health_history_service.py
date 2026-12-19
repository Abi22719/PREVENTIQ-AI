from collections import Counter
from typing import Any
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.classification import FaultInvestigationCase
from app.models.equipment import Equipment
from app.models.fault_detection import FaultDetectionRun
from app.models.investigation_agent import FailureInvestigationReport
from app.models.learning import MaintenanceOutcomeFeedback
from app.schemas.health_history import (
    EquipmentHealthHistoryOut,
    RecurringPatternOut,
    TimelineEventOut,
)


def retrieve_relevant_history(db: Session, equipment_id: int) -> EquipmentHealthHistoryOut:
    eq = db.scalar(
        select(Equipment)
        .options(joinedload(Equipment.components), joinedload(Equipment.maintenance_records))
        .where(Equipment.id == equipment_id)
    )
    if not eq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    timeline: list[TimelineEventOut] = []
    suspected_counter: Counter[str] = Counter()
    confirmed_counter: Counter[str] = Counter()
    latest_seen: dict[str, str] = {}

    # 1. Installation event
    timeline.append(
        TimelineEventOut(
            timestamp=f"{eq.installation_date.isoformat()}T00:00:00+00:00",
            event_type="installation",
            title=f"Asset Commissioned: {eq.asset_id}",
            summary=f"{eq.manufacturer} {eq.model} ({eq.category}) installed at {eq.location}.",
            certainty_status="confirmed_fact",
            details={"specifications": eq.specifications or {}},
        )
    )

    # 2. Maintenance & Component Replacement records
    for m in eq.maintenance_records:
        ts = m.performed_at.isoformat()
        timeline.append(
            TimelineEventOut(
                timestamp=ts,
                event_type="maintenance_record",
                title=m.title,
                summary=m.description or f"{m.maintenance_type} ({m.status})",
                certainty_status="confirmed_fact",
                details={"maintenance_type": m.maintenance_type, "status": m.status},
            )
        )

    for c in eq.components:
        if c.status == "replaced":
            ts = c.updated_at.isoformat()
            timeline.append(
                TimelineEventOut(
                    timestamp=ts,
                    event_type="component_replacement",
                    title=f"Component Replaced: {c.name}",
                    summary=f"{c.component_type} ({c.manufacturer or 'N/A'}) marked replaced.",
                    certainty_status="confirmed_fact",
                    details={"component_type": c.component_type, "notes": c.notes},
                )
            )

    # 3. Abnormal Detection Runs
    det_runs = list(
        db.scalars(
            select(FaultDetectionRun)
            .where(FaultDetectionRun.equipment_id == eq.id)
            .order_by(FaultDetectionRun.created_at.desc())
        ).all()
    )
    for dr in det_runs:
        if dr.anomaly_count > 0 or dr.fault_prediction_count > 0:
            ts = dr.created_at.isoformat()
            timeline.append(
                TimelineEventOut(
                    timestamp=ts,
                    event_type="abnormal_detection",
                    title=f"Abnormal Pattern Detected (Run #{dr.id})",
                    summary=f"Condition: {dr.overall_condition} — {dr.anomaly_count} anomaly record(s), {dr.fault_prediction_count} model fault prediction(s).",
                    certainty_status="suspected_hypothesis",
                    details={"anomaly_count": dr.anomaly_count, "condition": dr.overall_condition},
                )
            )

    # 4. Investigation Reports
    inv_reports = list(
        db.scalars(
            select(FailureInvestigationReport)
            .where(FailureInvestigationReport.equipment_id == eq.id)
            .order_by(FailureInvestigationReport.created_at.desc())
        ).all()
    )
    for ir in inv_reports:
        ts = ir.created_at.isoformat()
        top_cause = ir.possible_causes[0]["cause_name"] if ir.possible_causes else "unknown"
        suspected_counter[str(top_cause)] += 1
        latest_seen[str(top_cause)] = max(latest_seen.get(str(top_cause), ""), ts)
        timeline.append(
            TimelineEventOut(
                timestamp=ts,
                event_type="investigation_report",
                title=f"AI Failure Investigation Report #{ir.id}",
                summary=f"{ir.detected_abnormality} — Top suspected cause: {top_cause} (confidence: {ir.investigation_confidence_label}).",
                certainty_status="suspected_hypothesis",
                details={"confidence": ir.investigation_confidence_score, "top_cause": top_cause},
            )
        )

    # 5. Open-Set Investigation Technician Confirmations
    cases = list(
        db.scalars(
            select(FaultInvestigationCase).where(FaultInvestigationCase.equipment_id == eq.id)
        ).all()
    )
    for case in cases:
        if case.technician_confirmed_fault:
            ts = (case.confirmed_at or case.created_at).isoformat()
            lbl = case.technician_confirmed_fault
            confirmed_counter[lbl] += 1
            latest_seen[lbl] = max(latest_seen.get(lbl, ""), ts)
            timeline.append(
                TimelineEventOut(
                    timestamp=ts,
                    event_type="verified_outcome",
                    title=f"Technician Confirmed Fault: {lbl}",
                    summary=case.technician_notes or f"Confirmed during case #{case.id} inspection.",
                    certainty_status="verified_outcome",
                    details={"predicted": case.predicted_fault_category, "confirmed": lbl},
                )
            )
        elif case.predicted_fault_category not in {"normal", "normal_operation"}:
            suspected_counter[case.predicted_fault_category] += 1
            latest_seen[case.predicted_fault_category] = max(
                latest_seen.get(case.predicted_fault_category, ""), case.timestamp.isoformat()
            )

    # 6. Verified Maintenance Outcomes (Module 18)
    feedbacks = list(
        db.scalars(
            select(MaintenanceOutcomeFeedback).where(MaintenanceOutcomeFeedback.equipment_id == eq.id)
        ).all()
    )
    for fb in feedbacks:
        ts = (fb.verified_at or fb.created_at).isoformat()
        if fb.is_ground_truth_verified and fb.technician_confirmed_fault:
            confirmed_counter[fb.technician_confirmed_fault] += 1
            latest_seen[fb.technician_confirmed_fault] = max(
                latest_seen.get(fb.technician_confirmed_fault, ""), ts
            )
        if fb.replaced_components:
            timeline.append(
                TimelineEventOut(
                    timestamp=ts,
                    event_type="component_replacement",
                    title=f"Service Action ({fb.outcome_status}): {', '.join(fb.replaced_components)}",
                    summary=fb.maintenance_action_taken or f"Outcome: {fb.outcome_status}",
                    certainty_status="verified_outcome" if fb.is_ground_truth_verified else "informational",
                    details={"replaced_components": fb.replaced_components, "outcome": fb.outcome_status},
                )
            )
        else:
            timeline.append(
                TimelineEventOut(
                    timestamp=ts,
                    event_type="verified_outcome" if fb.is_ground_truth_verified else "maintenance_record",
                    title=f"Outcome Recorded ({fb.outcome_status})",
                    summary=f"{fb.maintenance_action_taken or 'Inspection'} — {fb.notes or 'No extra notes'}",
                    certainty_status="verified_outcome" if fb.is_ground_truth_verified else "informational",
                    details={"verified": fb.is_ground_truth_verified, "confirmed_fault": fb.technician_confirmed_fault},
                )
            )

    timeline.sort(key=lambda e: e.timestamp, reverse=True)

    all_keys = set(suspected_counter.keys()).union(set(confirmed_counter.keys()))
    patterns: list[RecurringPatternOut] = []
    for k in sorted(all_keys):
        c_cnt = confirmed_counter.get(k, 0)
        s_cnt = suspected_counter.get(k, 0)
        tot = c_cnt + s_cnt
        if tot >= 1:
            patterns.append(
                RecurringPatternOut(
                    pattern_key=k,
                    occurrence_count=tot,
                    confirmed_count=c_cnt,
                    suspected_count=s_cnt,
                    latest_occurrence=latest_seen.get(k),
                    summary=(
                        f"'{k}' observed {tot} time(s) ({c_cnt} verified/confirmed, {s_cnt} suspected hypothesis)."
                    ),
                )
            )
    patterns.sort(key=lambda p: (p.confirmed_count, p.occurrence_count), reverse=True)

    return EquipmentHealthHistoryOut(
        equipment_id=eq.id,
        asset_id=eq.asset_id,
        equipment_name=eq.name,
        current_operating_status=eq.operating_status,
        installation_date=eq.installation_date.isoformat(),
        total_timeline_events=len(timeline),
        recurring_patterns=patterns,
        timeline=timeline,
        memory_distinction_note=(
            "Historical timeline strictly separates verified repair outcomes / confirmed faults ('verified_outcome') "
            "from prior AI/statistical hypotheses ('suspected_hypothesis')."
        ),
    )
