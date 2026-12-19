from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.digital_twin import EquipmentDigitalTwin
from app.models.equipment import Equipment
from app.models.fault_detection import FaultDetectionRun
from app.schemas.simulator import RunCounterfactualRequest
from app.schemas.what_if import (
    WhatIfComparisonOut,
    WhatIfEvaluateRequest,
    WhatIfScenarioSummary,
)
from app.services import digital_twin_service, simulator_service


def _risk_label(score: float) -> str:
    if score >= 65:
        return "HIGH"
    if score >= 38:
        return "MEDIUM"
    return "LOW"


def evaluate_what_if_questions(
    db: Session,
    payload: WhatIfEvaluateRequest,
    user_id: int,
) -> WhatIfComparisonOut:
    eq = db.get(Equipment, payload.equipment_id)
    if not eq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    twin = digital_twin_service.get_or_initialize_twin(db, eq.id, user_id=user_id)
    latest_det = db.scalar(
        select(FaultDetectionRun)
        .where(FaultDetectionRun.equipment_id == eq.id)
        .order_by(FaultDetectionRun.created_at.desc())
        .limit(1)
    )

    current_cond: dict[str, Any] = {
        "operating_status": eq.operating_status,
        "latest_detection_condition": latest_det.overall_condition if latest_det else "not_analyzed",
        "twin_sync_status": twin.sync_status,
        "measured_values": twin.measured_values,
    }

    temp_penalty_frac = -min(0.15, max(0.0, payload.operating_temp_increase_c * 0.025))
    delay_growth = min(0.20, 0.025 + payload.delay_days * 0.002)

    scenario_specs = [
        (
            "What if maintenance is delayed?",
            "Defer Maintenance / Delay Service",
            "Expected continued efficiency decay and higher unplanned outage exposure.",
            RunCounterfactualRequest(
                equipment_id=eq.id,
                scenario_name=f"Delay Maintenance ({payload.delay_days} days)",
                scenario_type="baseline_continue_operating",
                horizon_days=payload.horizon_days,
                electricity_rate_per_kwh=payload.electricity_rate_per_kwh,
                degradation_growth_rate_per_week=delay_growth,
            ),
        ),
        (
            "What if the filter is replaced?",
            "Replace Filter Media Bank",
            "Expected static pressure drop reduction and ~10-15% fan power recovery.",
            RunCounterfactualRequest(
                equipment_id=eq.id,
                scenario_name="Replace Filter Media",
                scenario_type="replace_filter",
                horizon_days=payload.horizon_days,
                electricity_rate_per_kwh=payload.electricity_rate_per_kwh,
            ),
        ),
        (
            "What if the fan continues operating?",
            "Continue Fan Operation (Inspect Only)",
            "Sustained mechanical wear if belt/bearing issue exists; short planned check only.",
            RunCounterfactualRequest(
                equipment_id=eq.id,
                scenario_name="Continue Fan Operating (Monitor/Inspect)",
                scenario_type="inspect_equipment",
                horizon_days=payload.horizon_days,
                electricity_rate_per_kwh=payload.electricity_rate_per_kwh,
            ),
        ),
        (
            f"What if operating temperature increases (+{payload.operating_temp_increase_c} °C)?",
            "High Ambient / Thermal Load Stress",
            "Higher cooling coil & fan duty increases energy consumption and thermal risk.",
            RunCounterfactualRequest(
                equipment_id=eq.id,
                scenario_name=f"Operating Temp +{payload.operating_temp_increase_c} °C",
                scenario_type="custom",
                horizon_days=payload.horizon_days,
                electricity_rate_per_kwh=payload.electricity_rate_per_kwh,
                intervention_cost_usd=0.0,
                planned_downtime_hours=0.0,
                power_reduction_fraction=temp_penalty_frac,
            ),
        ),
        (
            "What if planned fan & preventive maintenance is scheduled?",
            "Schedule Fan & Preventive Maintenance",
            "Highest upfront service cost, lowest residual operational risk.",
            RunCounterfactualRequest(
                equipment_id=eq.id,
                scenario_name="Schedule Preventive Maintenance",
                scenario_type="schedule_maintenance",
                horizon_days=payload.horizon_days,
                electricity_rate_per_kwh=payload.electricity_rate_per_kwh,
            ),
        ),
    ]

    summaries: list[WhatIfScenarioSummary] = []
    for question, action_label, impact_text, req in scenario_specs:
        run = simulator_service.run_counterfactual_scenario(db, req, user_id)
        eo = run.estimated_outcomes
        c_p10 = float(eo["simulated_total_cost_usd"]["p10"])
        c_p50 = float(eo["simulated_total_cost_usd"]["p50_median"])
        c_p90 = float(eo["simulated_total_cost_usd"]["p90"])
        spread_ratio = (c_p90 - c_p10) / max(c_p50, 1.0)
        unc_label = "HIGH" if spread_ratio > 0.30 else ("MEDIUM" if spread_ratio > 0.15 else "LOW")
        risk_val = float(eo["relative_risk_indicator"]["p50_median"])

        summaries.append(
            WhatIfScenarioSummary(
                scenario_id=run.id,
                scenario_name=run.scenario_name,
                question_answered=question,
                maintenance_action=action_label,
                estimated_cost_usd=c_p50,
                cost_uncertainty_range_usd=[c_p10, c_p90],
                estimated_downtime_hours=float(eo["downtime_hours_range"]["p50_median"]),
                estimated_energy_kwh=float(eo["simulated_energy_kwh"]["p50_median"]),
                expected_operational_impact=impact_text,
                risk_level=_risk_label(risk_val),
                risk_score=risk_val,
                assumptions=run.documented_assumptions,
                uncertainty_level=unc_label,
                is_simulated=True,
            )
        )

    lowest_cost = min(summaries, key=lambda s: s.estimated_cost_usd).scenario_name
    lowest_dt = min(summaries, key=lambda s: s.estimated_downtime_hours).scenario_name
    lowest_risk = min(summaries, key=lambda s: s.risk_score).scenario_name

    return WhatIfComparisonOut(
        equipment_id=eq.id,
        asset_id=eq.asset_id,
        equipment_name=eq.name,
        current_operating_condition=current_cond,
        lowest_cost_scenario=lowest_cost,
        lowest_downtime_scenario=lowest_dt,
        lowest_risk_scenario=lowest_risk,
        scenarios=summaries,
        simulation_notice=(
            "ALL SCENARIO VALUES ARE SIMULATED ESTIMATES (is_simulated=True). "
            "Simulations compare relative trade-offs under stated assumptions and do NOT predict exact real-world outcomes."
        ),
    )
