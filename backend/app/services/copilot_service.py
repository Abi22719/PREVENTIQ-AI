import re
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.copilot import CopilotConversation, CopilotMessage, TechnicalDocument
from app.models.early_warning import EarlyWarningAlert
from app.models.equipment import Equipment, EquipmentComponent
from app.models.fault_detection import FaultDetectionRun
from app.models.ingestion import SensorReading
from app.models.investigation_agent import FailureInvestigationReport
from app.schemas.copilot import CopilotAskRequest, CopilotFeedbackRequest
from app.services import gemini_service, governance_service, health_history_service


DEFAULT_SOP_DOCS = [
    {
        "doc_code": "SOP-AHU-FILT-01",
        "title": "Supply Air Filter Restriction & Differential Pressure Inspection",
        "equipment_category": "AHU",
        "fault_topic": "filter_restriction",
        "section_title": "Section 4.2: Filter Pressure Drop & Airflow Verification",
        "content": (
            "Approved procedure for diagnosing suspected air filter fouling or restriction. "
            "Measure static pressure drop across the pre-filter and bag filter bank using a calibrated manometer. "
            "Compare against nameplate clean/dirty differential pressure thresholds before replacing media."
        ),
        "inspection_steps": [
            "Verify LOTO isolation or safe inspection clearance before opening AHU filter access doors.",
            "Check differential pressure gauge/transmitter readings across primary and secondary filter banks.",
            "Inspect filter media for dust loading, moisture collapse, or bypass gaps around frame seals.",
            "Verify supply airflow CFM stabilizes after replacement and log filter change in maintenance history.",
        ],
    },
    {
        "doc_code": "SOP-AHU-FAN-02",
        "title": "Supply & Return Fan Drive, Belt & Vibration Troubleshooting",
        "equipment_category": "AHU",
        "fault_topic": "fan_degradation",
        "section_title": "Section 5.1: Rotating Assembly & Drive Inspection",
        "content": (
            "Approved procedure for elevated fan vibration, speed hunting, or motor current drift. "
            "Inspect V-belt tension, sheave alignment, shaft bearings, and VFD frequency command vs feedback."
        ),
        "inspection_steps": [
            "Confirm fan VFD speed command matches measured RPM / airflow trend.",
            "Perform lockout/tagout before inspecting V-belt wear, glazing, and tension deflection.",
            "Inspect fan wheel for debris buildup or imbalance and check bearing housing temperature/vibration.",
            "Record corrective findings and post-repair vibration reading.",
        ],
    },
    {
        "doc_code": "SOP-AHU-COIL-03",
        "title": "Cooling & Heating Coil Heat Transfer & Fouling Diagnostic Guide",
        "equipment_category": "AHU",
        "fault_topic": "coil_performance_issue",
        "section_title": "Section 6.3: Coil Delta-T & Valve Authority Verification",
        "content": (
            "Approved procedure for supply air temperature drift despite high cooling/heating valve demand. "
            "Separate water-side valve/flow restrictions from air-side fin fouling or air lock."
        ),
        "inspection_steps": [
            "Compare mixed-air temperature, supply-air temperature, and chilled/hot water delta-T.",
            "Confirm control valve actuator stem physically moves from 0% to 100% with BMS command.",
            "Inspect coil fin face for lint/scale fouling and flush condensate drain pan.",
            "Verify strainer differential pressure if water flow appears restricted.",
        ],
    },
    {
        "doc_code": "SOP-AHU-DAMP-04",
        "title": "Motorized Outside/Return Damper Linkage & Actuator Procedure",
        "equipment_category": "AHU",
        "fault_topic": "stuck_damper",
        "section_title": "Section 3.4: Damper Blade Travel & Mixed Air Check",
        "content": (
            "Approved procedure for suspected stuck outdoor, return, or exhaust air dampers causing "
            "mixed-air temperature anomalies or unexpected static pressure."
        ),
        "inspection_steps": [
            "Command damper actuator between 0%, 50%, and 100% and observe blade linkage rotation.",
            "Check set screws on damper shaft coupling for slippage.",
            "Inspect blade edge seals and lubricate linkage pivots per OEM manual.",
            "Cross-check mixed-air sensor temperature against outside-air and return-air temperatures.",
        ],
    },
    {
        "doc_code": "SOP-SENS-CAL-05",
        "title": "HVAC Sensor Drift, Frozen Reading & Loop Verification Standard",
        "equipment_category": "AHU",
        "fault_topic": "sensor_malfunction",
        "section_title": "Section 2.1: Field Reference & Signal Continuity Check",
        "content": (
            "Approved verification standard before dispatching mechanical repairs when readings appear "
            "frozen, clipped, noisy, or physically inconsistent with neighboring sensors."
        ),
        "inspection_steps": [
            "Compare suspect BMS reading against a calibrated handheld reference probe at the sensor well/duct.",
            "Inspect 4-20mA / 0-10V wiring termination, shielding, and BACnet/Modbus polling status.",
            "Verify no physical obstruction covers the sensing element or static pressure pickup tube.",
            "Document whether issue was sensor calibration/wiring vs genuine equipment malfunction.",
        ],
    },
]


def ensure_approved_technical_docs(db: Session) -> None:
    existing_codes = set(db.scalars(select(TechnicalDocument.doc_code)).all())
    added = False
    for doc in DEFAULT_SOP_DOCS:
        if doc["doc_code"] not in existing_codes:
            db.add(TechnicalDocument(**doc, is_approved=True))
            added = True
    if added:
        db.commit()


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9_]+", text.lower()) if len(t) >= 3}


def _match_documents(
    db: Session,
    question: str,
    equipment_category: Optional[str],
    context_keywords: set[str],
) -> list[TechnicalDocument]:
    ensure_approved_technical_docs(db)
    docs = list(
        db.scalars(
            select(TechnicalDocument).where(TechnicalDocument.is_approved.is_(True))
        ).all()
    )
    q_tokens = _tokenize(question) | context_keywords
    scored: list[tuple[int, TechnicalDocument]] = []
    for d in docs:
        doc_tokens = _tokenize(f"{d.doc_code} {d.title} {d.fault_topic} {d.section_title} {d.content}")
        overlap = len(q_tokens & doc_tokens)
        if equipment_category and d.equipment_category.lower() == equipment_category.lower():
            overlap += 1
        # Boost direct topic hits
        topic_words = set(d.fault_topic.split("_"))
        if q_tokens & topic_words:
            overlap += 3
        if overlap > 1:
            scored.append((overlap, d))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [d for _, d in scored[:3]]


def ask_copilot(db: Session, payload: CopilotAskRequest, user_id: int) -> CopilotConversation:
    ensure_approved_technical_docs(db)

    equipment: Optional[Equipment] = None
    if payload.equipment_id is not None:
        equipment = db.get(Equipment, payload.equipment_id)
        if not equipment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    conv: Optional[CopilotConversation] = None
    if payload.conversation_id is not None:
        conv = db.get(CopilotConversation, payload.conversation_id)
        if not conv:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
        if equipment is None and conv.equipment_id is not None:
            equipment = db.get(Equipment, conv.equipment_id)

    if conv is None:
        title_prefix = equipment.name if equipment else "General Fleet"
        conv = CopilotConversation(
            equipment_id=equipment.id if equipment else None,
            user_id=user_id,
            title=f"{title_prefix}: {payload.question[:80]}",
        )
        db.add(conv)
        db.flush()

    db.add(
        CopilotMessage(
            conversation_id=conv.id,
            role="user",
            question_text=payload.question,
            structured_response=None,
        )
    )

    if equipment is None:
        # Without equipment selected, check if question matches approved SOP docs generally
        matched_docs = _match_documents(db, payload.question, None, set())
        doc_refs = [
            {
                "doc_code": d.doc_code,
                "title": d.title,
                "section_title": d.section_title,
                "fault_topic": d.fault_topic,
            }
            for d in matched_docs
        ]
        steps = [s for d in matched_docs for s in (d.inspection_steps or [])[:2]]
        structured = {
            "problem_summary": (
                "No specific equipment asset was selected for live telemetry lookup; "
                "response is limited to matching approved SOP documents."
                if matched_docs
                else "Insufficient evidence: select an equipment asset or specify an HVAC fault topic covered by approved SOP documents."
            ),
            "relevant_equipment_information": {
                "status": "not_selected",
                "note": "Select an equipment record to inspect live sensor readings, alerts, and repair history.",
            },
            "supporting_sensor_evidence": ["No equipment selected; live telemetry not retrieved."],
            "relevant_historical_incidents": ["No equipment selected; failure memory not queried."],
            "recommended_inspection_steps": steps
            or ["Select an equipment asset in the Copilot header and re-run your question for asset-specific steps."],
            "document_references": doc_refs,
            "confidence_or_limitations": (
                "Limited to approved SOP text only because no equipment_id was supplied. "
                "PreventIQ Copilot does not fabricate equipment specifications or sensor readings."
            ),
            "insufficient_evidence": True,
        }
        db.add(
            CopilotMessage(
                conversation_id=conv.id,
                role="assistant",
                question_text=payload.question,
                structured_response=structured,
            )
        )
        db.commit()
        db.refresh(conv)
        return conv

    # Equipment-specific grounded retrieval
    components = list(
        db.scalars(select(EquipmentComponent).where(EquipmentComponent.equipment_id == equipment.id)).all()
    )
    readings = list(
        db.scalars(
            select(SensorReading)
            .where(SensorReading.equipment_id == equipment.id, SensorReading.is_valid.is_(True))
            .order_by(desc(SensorReading.timestamp))
            .limit(40)
        ).all()
    )
    latest_inv = db.scalar(
        select(FailureInvestigationReport)
        .where(FailureInvestigationReport.equipment_id == equipment.id)
        .order_by(desc(FailureInvestigationReport.created_at))
    )
    latest_fd = db.scalar(
        select(FaultDetectionRun)
        .where(FaultDetectionRun.equipment_id == equipment.id)
        .order_by(desc(FaultDetectionRun.created_at))
    )
    active_alerts = list(
        db.scalars(
            select(EarlyWarningAlert)
            .where(EarlyWarningAlert.equipment_id == equipment.id)
            .order_by(desc(EarlyWarningAlert.created_at))
            .limit(3)
        ).all()
    )
    history = health_history_service.retrieve_relevant_history(db, equipment.id)

    # Summarize latest readings per sensor
    latest_by_sensor: dict[str, SensorReading] = {}
    for r in readings:
        if r.sensor_name not in latest_by_sensor:
            latest_by_sensor[r.sensor_name] = r

    sensor_evidence: list[str] = []
    context_tokens: set[str] = set()
    for name, r in list(latest_by_sensor.items())[:8]:
        ts_str = r.timestamp.isoformat() if r.timestamp else "unknown timestamp"
        sensor_evidence.append(f"{name} ({r.sensor_type}): {r.numeric_value} {r.unit} @ {ts_str}")
        context_tokens |= _tokenize(f"{name} {r.sensor_type}")

    if latest_inv:
        sensor_evidence.append(
            f"Latest AI Investigation (#{latest_inv.id}, {latest_inv.investigation_confidence_label} confidence): {latest_inv.detected_abnormality}"
        )
        context_tokens |= _tokenize(latest_inv.detected_abnormality)
        for cause in latest_inv.possible_causes or []:
            context_tokens |= _tokenize(str(cause.get("cause_name", "")))
    if latest_fd:
        fd_rate = latest_fd.anomaly_count / max(latest_fd.total_samples, 1)
        sensor_evidence.append(
            f"Latest Fault Detection Run (#{latest_fd.id}): anomaly_rate={fd_rate:.1%}, anomalies={latest_fd.anomaly_count}/{latest_fd.total_samples}"
        )
    for al in active_alerts:
        sensor_evidence.append(f"Alert [{al.warning_level} / {al.alert_status}]: {al.detected_abnormality}")
        context_tokens |= _tokenize(al.detected_abnormality)

    historical_incidents: list[str] = []
    for ev in history.timeline[:5]:
        historical_incidents.append(
            f"[{ev.certainty_status}] {ev.title} ({ev.timestamp[:10]}): {ev.summary}"
        )
        context_tokens |= _tokenize(f"{ev.title} {ev.summary}")
    for pat in history.recurring_patterns[:3]:
        historical_incidents.append(
            f"[recurring_pattern] {pat.pattern_key} (occurrences={pat.occurrence_count}, confirmed={pat.confirmed_count})"
        )

    matched_docs = _match_documents(db, payload.question, equipment.category, context_tokens)
    doc_refs = [
        {
            "doc_code": d.doc_code,
            "title": d.title,
            "section_title": d.section_title,
            "fault_topic": d.fault_topic,
        }
        for d in matched_docs
    ]

    recommended_steps: list[str] = []
    if latest_inv and latest_inv.recommended_inspections:
        recommended_steps.extend(latest_inv.recommended_inspections[:4])
    for d in matched_docs:
        for st in d.inspection_steps or []:
            if st not in recommended_steps:
                recommended_steps.append(st)

    missing_gaps: list[str] = []
    if not readings:
        missing_gaps.append("No valid sensor readings recorded for this equipment.")
    if not historical_incidents:
        missing_gaps.append("No prior maintenance or verified repair history recorded.")
    if not matched_docs:
        missing_gaps.append("No approved SOP document strongly matched the query keywords.")
    if latest_inv and latest_inv.missing_evidence:
        missing_gaps.extend(latest_inv.missing_evidence[:3])

    insufficient = len(readings) == 0 and latest_inv is None and len(matched_docs) == 0

    if insufficient:
        problem_summary = (
            f"Insufficient evidence found for {equipment.name} ({equipment.asset_id}): "
            "neither live sensor readings, active investigation reports, nor matching approved SOP topics were found."
        )
    elif latest_inv:
        top_cause = (
            latest_inv.possible_causes[0].get("cause_name")
            if latest_inv.possible_causes
            else "undetermined suspected fault"
        )
        problem_summary = (
            f"{equipment.name} ({equipment.asset_id}) has active investigation #{latest_inv.id}: "
            f"{latest_inv.detected_abnormality}. Top suspected hypothesis: {top_cause} "
            "(hypotheses remain unconfirmed until technician inspection)."
        )
    elif active_alerts:
        problem_summary = (
            f"{equipment.name} ({equipment.asset_id}) currently shows a {active_alerts[0].warning_level} alert: "
            f"{active_alerts[0].detected_abnormality}."
        )
    else:
        problem_summary = (
            f"{equipment.name} ({equipment.asset_id}) operating status is '{equipment.operating_status}'. "
            f"Retrieved {len(latest_by_sensor)} latest sensor channel(s) and {len(matched_docs)} approved SOP reference(s)."
        )

    confidence_notes = (
        f"Grounded solely in database telemetry ({len(readings)} readings), "
        f"health history ({len(history.timeline)} events), and {len(matched_docs)} approved SOP document(s)."
    )
    if missing_gaps:
        confidence_notes += " Evidence gaps: " + " | ".join(missing_gaps)

    structured = {
        "problem_summary": problem_summary,
        "relevant_equipment_information": {
            "equipment_id": equipment.id,
            "asset_id": equipment.asset_id,
            "name": equipment.name,
            "category": equipment.category,
            "location": equipment.location,
            "operating_status": equipment.operating_status,
            "manufacturer": equipment.manufacturer or "not_recorded",
            "model": equipment.model or "not_recorded",
            "components_count": len(components),
        },
        "supporting_sensor_evidence": sensor_evidence
        or ["No valid sensor readings found for this equipment in the database."],
        "relevant_historical_incidents": historical_incidents
        or ["No prior maintenance records, fault classifications, or verified repairs found for this asset."],
        "recommended_inspection_steps": recommended_steps
        or ["Perform baseline visual inspection and upload recent sensor telemetry before requesting fault steps."],
        "document_references": doc_refs,
        "confidence_or_limitations": confidence_notes,
        "insufficient_evidence": insufficient,
        "ai_engine": "deterministic-fallback",
    }

    gemini_res = gemini_service.run_gemini_task(
        "copilot",
        {
            "question": payload.question,
            "equipment": structured["relevant_equipment_information"],
            "sensor_evidence": structured["supporting_sensor_evidence"],
            "historical_incidents": structured["relevant_historical_incidents"],
            "approved_sop_docs": [
                {
                    "doc_code": d.doc_code,
                    "title": d.title,
                    "section_title": d.section_title,
                    "content": d.content,
                    "inspection_steps": d.inspection_steps,
                }
                for d in matched_docs
            ],
            "missing_gaps": missing_gaps,
        },
    )
    if gemini_res.get("used_gemini") and isinstance(gemini_res.get("analysis"), dict):
        ai = gemini_res["analysis"]
        structured["problem_summary"] = str(ai.get("problem_summary") or structured["problem_summary"])
        if isinstance(ai.get("supporting_sensor_evidence"), list) and ai["supporting_sensor_evidence"]:
            structured["supporting_sensor_evidence"] = [str(x) for x in ai["supporting_sensor_evidence"][:8]]
        if isinstance(ai.get("relevant_historical_incidents"), list) and ai["relevant_historical_incidents"]:
            structured["relevant_historical_incidents"] = [str(x) for x in ai["relevant_historical_incidents"][:6]]
        if isinstance(ai.get("recommended_inspection_steps"), list) and ai["recommended_inspection_steps"]:
            structured["recommended_inspection_steps"] = [str(x) for x in ai["recommended_inspection_steps"][:6]]
        if ai.get("confidence_or_limitations"):
            structured["confidence_or_limitations"] = str(ai["confidence_or_limitations"])
        if isinstance(ai.get("insufficient_evidence"), bool):
            structured["insufficient_evidence"] = ai["insufficient_evidence"] or insufficient
        structured["ai_engine"] = f"google-gemini-genai ({gemini_res.get('model')})"

    db.add(
        CopilotMessage(
            conversation_id=conv.id,
            role="assistant",
            question_text=payload.question,
            structured_response=structured,
        )
    )
    governance_service.record_audit_log(
        db,
        module="copilot",
        action="copilot_question",
        entity_type="copilot_conversation",
        entity_id=str(conv.id),
        actor_user_id=user_id,
        details={"equipment_id": equipment.id, "insufficient_evidence": insufficient},
        commit=False,
    )
    db.commit()
    db.refresh(conv)
    return conv


def submit_copilot_feedback(
    db: Session, message_id: int, payload: CopilotFeedbackRequest, user_id: int
) -> CopilotMessage:
    msg = db.get(CopilotMessage, message_id)
    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Copilot message not found.")
    msg.technician_feedback = payload.technician_feedback
    if payload.technician_observation is not None:
        msg.technician_observation = payload.technician_observation
    governance_service.record_audit_log(
        db,
        module="copilot",
        action="copilot_feedback",
        entity_type="copilot_message",
        entity_id=str(msg.id),
        actor_user_id=user_id,
        details={"feedback": payload.technician_feedback},
        commit=False,
    )
    db.commit()
    db.refresh(msg)
    return msg
