from typing import Any, Optional

import numpy as np
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.digital_twin import EquipmentDigitalTwin
from app.models.equipment import Equipment
from app.models.simulator import CounterfactualScenarioRun
from app.schemas.simulator import CompareScenariosRequest, RunCounterfactualRequest


SCENARIO_PRESETS: dict[str, dict[str, Any]] = {
    "baseline_continue_operating": {
        "label": "Continue Operating Without Intervention (Baseline)",
        "intervention_cost_usd": 0.0,
        "planned_downtime_hours": 0.0,
        "power_reduction_fraction": 0.0,
        "degradation_multiplier": 1.0,
        "unplanned_risk_factor": 1.0,
        "assumption": "Assumes current resistance/efficiency penalty persists and compounds linearly/weakly over the horizon.",
    },
    "inspect_equipment": {
        "label": "Targeted Field Inspection",
        "intervention_cost_usd": 220.0,
        "planned_downtime_hours": 1.0,
        "power_reduction_fraction": 0.02,
        "degradation_multiplier": 0.65,
        "unplanned_risk_factor": 0.70,
        "assumption": "Assumes inspection identifies minor damper/sensor offsets without major parts replacement.",
    },
    "replace_filter": {
        "label": "Replace Filter Media Bank",
        "intervention_cost_usd": 480.0,
        "planned_downtime_hours": 1.5,
        "power_reduction_fraction": 0.12,
        "degradation_multiplier": 0.20,
        "unplanned_risk_factor": 0.35,
        "assumption": "Assumes filter replacement lowers static pressure drop by ~10–15%, reducing fan kW under affinity laws.",
    },
    "inspect_fan": {
        "label": "Inspect & Realign Supply Fan / Belt / Bearings",
        "intervention_cost_usd": 650.0,
        "planned_downtime_hours": 2.5,
        "power_reduction_fraction": 0.09,
        "degradation_multiplier": 0.25,
        "unplanned_risk_factor": 0.30,
        "assumption": "Assumes belt tensioning / bearing service restores nominal mechanical drive efficiency.",
    },
    "schedule_maintenance": {
        "label": "Schedule Planned Preventive Maintenance Window",
        "intervention_cost_usd": 850.0,
        "planned_downtime_hours": 3.0,
        "power_reduction_fraction": 0.14,
        "degradation_multiplier": 0.15,
        "unplanned_risk_factor": 0.25,
        "assumption": "Assumes bundled off-peak preventive service (filter + coil + actuator calibration).",
    },
    "custom": {
        "label": "Custom Operating Scenario",
        "intervention_cost_usd": 300.0,
        "planned_downtime_hours": 1.5,
        "power_reduction_fraction": 0.05,
        "degradation_multiplier": 0.50,
        "unplanned_risk_factor": 0.55,
        "assumption": "Uses user-specified parameter overrides.",
    },
}


def _resolve_baseline_power(db: Session, equipment_id: int, override_kw: Optional[float]) -> float:
    if override_kw is not None:
        return float(override_kw)
    twin = db.scalar(select(EquipmentDigitalTwin).where(EquipmentDigitalTwin.equipment_id == equipment_id))
    if twin and twin.measured_values:
        for v in twin.measured_values.values():
            if isinstance(v, dict) and v.get("sensor_type") == "energy_consumption" and v.get("value"):
                return float(v["value"])
    if twin and twin.operating_parameters.get("rated_power_kw"):
        return float(twin.operating_parameters["rated_power_kw"])
    return 15.5


def run_counterfactual_scenario(
    db: Session,
    payload: RunCounterfactualRequest,
    user_id: int,
) -> CounterfactualScenarioRun:
    eq = db.get(Equipment, payload.equipment_id)
    if not eq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    preset = SCENARIO_PRESETS[payload.scenario_type]
    base_kw = _resolve_baseline_power(db, eq.id, payload.baseline_power_kw)
    weeks = payload.horizon_days / 7.0
    total_hours = payload.horizon_days * payload.operating_hours_per_day

    intervention_cost = (
        payload.intervention_cost_usd
        if payload.intervention_cost_usd is not None
        else float(preset["intervention_cost_usd"])
    )
    planned_downtime = (
        payload.planned_downtime_hours
        if payload.planned_downtime_hours is not None
        else float(preset["planned_downtime_hours"])
    )
    pwr_reduction = (
        payload.power_reduction_fraction
        if payload.power_reduction_fraction is not None
        else float(preset["power_reduction_fraction"])
    )
    deg_mult = float(preset["degradation_multiplier"])
    risk_factor = float(preset["unplanned_risk_factor"])

    # Deterministic baseline energy without intervention
    baseline_deg_factor = 1.0 + 0.5 * payload.degradation_growth_rate_per_week * weeks
    baseline_energy_kwh = base_kw * total_hours * baseline_deg_factor
    baseline_cost_usd = baseline_energy_kwh * payload.electricity_rate_per_kwh

    # Monte Carlo simulation with transparent parameter uncertainty (±15% power/degradation variance)
    rng = np.random.default_rng(42 + len(payload.scenario_type))
    n_mc = payload.monte_carlo_iterations

    mc_power_red = np.clip(rng.normal(pwr_reduction, max(0.02, abs(pwr_reduction) * 0.25), n_mc), -0.1, 0.5)
    mc_deg_growth = np.clip(
        rng.normal(payload.degradation_growth_rate_per_week * deg_mult, 0.006, n_mc), 0.0, 0.25
    )
    mc_unplanned_downtime = (
        rng.exponential(scale=max(0.5, 4.0 * risk_factor * (weeks / 4.0)), size=n_mc)
        if payload.scenario_type == "baseline_continue_operating"
        else rng.exponential(scale=max(0.2, 1.5 * risk_factor * (weeks / 4.0)), size=n_mc)
    )

    eff_hours = max(0.0, total_hours - planned_downtime)
    sim_deg_factor = 1.0 + 0.5 * mc_deg_growth * weeks
    sim_energy_kwh = base_kw * (1.0 - mc_power_red) * eff_hours * sim_deg_factor
    sim_energy_cost = sim_energy_kwh * payload.electricity_rate_per_kwh + intervention_cost
    sim_total_downtime = planned_downtime + mc_unplanned_downtime

    energy_delta = sim_energy_kwh - baseline_energy_kwh
    cost_delta = sim_energy_cost - baseline_cost_usd
    # Relative risk index (0..100 heuristic score based on degradation + unplanned downtime exposure)
    sim_risk_index = np.clip(20.0 + 55.0 * risk_factor + mc_deg_growth * 150.0, 5.0, 98.0)

    def _p10_50_90(arr: np.ndarray) -> dict[str, float]:
        return {
            "p10": round(float(np.percentile(arr, 10)), 2),
            "p50_median": round(float(np.percentile(arr, 50)), 2),
            "p90": round(float(np.percentile(arr, 90)), 2),
        }

    estimated_outcomes = {
        "is_simulated": True,
        "baseline_energy_kwh": round(baseline_energy_kwh, 2),
        "baseline_energy_cost_usd": round(baseline_cost_usd, 2),
        "simulated_energy_kwh": _p10_50_90(sim_energy_kwh),
        "energy_delta_kwh": _p10_50_90(energy_delta),
        "simulated_total_cost_usd": _p10_50_90(sim_energy_cost),
        "net_cost_delta_usd": _p10_50_90(cost_delta),
        "downtime_hours_range": _p10_50_90(sim_total_downtime),
        "planned_downtime_hours": planned_downtime,
        "intervention_cost_usd": intervention_cost,
        "relative_risk_indicator": _p10_50_90(sim_risk_index),
    }

    # One-at-a-time sensitivity analysis (±20% perturbation on key drivers)
    def _eval_det_cost(kw: float, rate: float, red: float) -> float:
        e = kw * (1.0 - red) * eff_hours * (1.0 + 0.5 * payload.degradation_growth_rate_per_week * deg_mult * weeks)
        return e * rate + intervention_cost

    mid_cost = _eval_det_cost(base_kw, payload.electricity_rate_per_kwh, pwr_reduction)
    sensitivity = [
        {
            "parameter": "baseline_power_kw (±20%)",
            "low_case_cost_usd": round(_eval_det_cost(base_kw * 0.8, payload.electricity_rate_per_kwh, pwr_reduction), 2),
            "base_case_cost_usd": round(mid_cost, 2),
            "high_case_cost_usd": round(_eval_det_cost(base_kw * 1.2, payload.electricity_rate_per_kwh, pwr_reduction), 2),
        },
        {
            "parameter": "electricity_rate_per_kwh (±20%)",
            "low_case_cost_usd": round(_eval_det_cost(base_kw, payload.electricity_rate_per_kwh * 0.8, pwr_reduction), 2),
            "base_case_cost_usd": round(mid_cost, 2),
            "high_case_cost_usd": round(_eval_det_cost(base_kw, payload.electricity_rate_per_kwh * 1.2, pwr_reduction), 2),
        },
        {
            "parameter": "power_reduction_fraction (±20%)",
            "low_case_cost_usd": round(_eval_det_cost(base_kw, payload.electricity_rate_per_kwh, max(0.0, pwr_reduction * 0.8)), 2),
            "base_case_cost_usd": round(mid_cost, 2),
            "high_case_cost_usd": round(_eval_det_cost(base_kw, payload.electricity_rate_per_kwh, min(0.5, pwr_reduction * 1.2)), 2),
        },
    ]

    assumptions = [
        preset["assumption"],
        f"Operating schedule assumed at {payload.operating_hours_per_day} hrs/day over {payload.horizon_days} days at ${payload.electricity_rate_per_kwh}/kWh.",
        f"Monte Carlo simulation ran {n_mc} iterations sampling efficiency, degradation, and unplanned downtime uncertainty.",
    ]
    constraints = {
        "max_power_reduction_fraction": 0.5,
        "min_operating_hours": 0.0,
        "equation": "Energy = Base_kW * (1 - power_reduction) * eff_hours * (1 + 0.5 * deg_rate * weeks)",
    }

    run = CounterfactualScenarioRun(
        equipment_id=eq.id,
        scenario_name=payload.scenario_name or preset["label"],
        scenario_type=payload.scenario_type,
        baseline_parameters={
            "baseline_power_kw": base_kw,
            "degradation_growth_rate_per_week": payload.degradation_growth_rate_per_week,
            "horizon_days": payload.horizon_days,
        },
        input_parameters={
            "operating_hours_per_day": payload.operating_hours_per_day,
            "electricity_rate_per_kwh": payload.electricity_rate_per_kwh,
            "intervention_cost_usd": intervention_cost,
            "planned_downtime_hours": planned_downtime,
            "power_reduction_fraction": pwr_reduction,
        },
        documented_assumptions=assumptions,
        engineering_constraints=constraints,
        monte_carlo_iterations=n_mc,
        estimated_outcomes=estimated_outcomes,
        sensitivity_analysis=sensitivity,
        is_simulated=True,
        simulation_disclaimer=(
            "SIMULATED ESTIMATE: All energy, cost, downtime, and risk values are counterfactual model outputs under "
            "documented assumptions. They are NOT guaranteed financial savings or exact predictions of future equipment failure."
        ),
        created_by=user_id,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def compare_scenarios(
    db: Session,
    payload: CompareScenariosRequest,
    user_id: int,
) -> list[CounterfactualScenarioRun]:
    results = []
    for stype in payload.scenario_types:
        req = RunCounterfactualRequest(
            equipment_id=payload.equipment_id,
            scenario_type=stype,
            horizon_days=payload.horizon_days,
            electricity_rate_per_kwh=payload.electricity_rate_per_kwh,
            monte_carlo_iterations=payload.monte_carlo_iterations,
        )
        results.append(run_counterfactual_scenario(db, req, user_id))
    return results
