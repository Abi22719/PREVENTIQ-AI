from datetime import date, datetime, timezone
from typing import Any, Optional

from fastapi import HTTPException, status
from ortools.linear_solver import pywraplp
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.causal import CausalInvestigation
from app.models.equipment import Equipment
from app.models.fault_detection import FaultDetectionRun
from app.models.optimizer import (
    MaintenanceOptimizationOption,
    MaintenanceOptimizationRun,
)
from app.models.simulator import CounterfactualScenarioRun
from app.schemas.optimizer import ApproveOptimizationRequest, RunOptimizationRequest
from app.services import governance_service


CRITICALITY_RISK_MULTIPLIER = {
    "low": 0.85,
    "medium": 1.0,
    "high": 1.25,
    "critical": 1.50,
}


def run_multi_objective_optimization(
    db: Session,
    payload: RunOptimizationRequest,
    user_id: int,
) -> MaintenanceOptimizationRun:
    eq = db.get(Equipment, payload.equipment_id)
    if not eq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    # Gather upstream predictive, causal, and simulation context
    det_run = (
        db.get(FaultDetectionRun, payload.detection_run_id)
        if payload.detection_run_id
        else db.scalar(
            select(FaultDetectionRun)
            .where(FaultDetectionRun.equipment_id == eq.id)
            .order_by(FaultDetectionRun.created_at.desc())
            .limit(1)
        )
    )
    causal_inv = (
        db.scalar(
            select(CausalInvestigation)
            .options(joinedload(CausalInvestigation.hypotheses))
            .where(CausalInvestigation.id == payload.causal_investigation_id)
        )
        if payload.causal_investigation_id
        else db.scalar(
            select(CausalInvestigation)
            .options(joinedload(CausalInvestigation.hypotheses))
            .where(CausalInvestigation.equipment_id == eq.id)
            .order_by(CausalInvestigation.created_at.desc())
            .limit(1)
        )
    )
    sim_runs = list(
        db.scalars(
            select(CounterfactualScenarioRun)
            .where(CounterfactualScenarioRun.equipment_id == eq.id)
            .order_by(CounterfactualScenarioRun.created_at.desc())
            .limit(10)
        ).all()
    )
    sim_by_type = {s.scenario_type: s for s in sim_runs}

    # Derive baseline severity from predictive + causal inputs
    anomaly_rate = float(det_run.summary.get("anomaly_rate", 0.15)) if det_run else 0.15
    top_causal_plausibility = (
        float(max(h.plausibility_score for h in causal_inv.hypotheses))
        if (causal_inv and causal_inv.hypotheses)
        else 0.50
    )
    top_component = (
        causal_inv.hypotheses[0].component_type
        if (causal_inv and causal_inv.hypotheses)
        else "filter"
    )
    crit_mult = CRITICALITY_RISK_MULTIPLIER[payload.equipment_criticality]

    # Deadline urgency factor
    deadline_days = (
        (payload.maintenance_deadline - date.today()).days
        if payload.maintenance_deadline
        else 14
    )
    urgent_deadline = deadline_days <= 3

    def _sim_energy_cost(stype: str, default_energy: float, default_cost: float, default_dt: float, default_risk: float) -> tuple[float, float, float, float]:
        s = sim_by_type.get(stype)
        if not s:
            return default_energy, default_cost, default_dt, default_risk
        eo = s.estimated_outcomes
        return (
            float(eo["simulated_energy_kwh"]["p50_median"]),
            float(eo["simulated_total_cost_usd"]["p50_median"]),
            float(eo["downtime_hours_range"]["p50_median"]),
            float(eo["relative_risk_indicator"]["p50_median"]),
        )

    base_energy_mon, base_cost_mon, base_dt_mon, base_risk_mon = _sim_energy_cost(
        "baseline_continue_operating", 6900.0, 970.0, 3.5, 72.0
    )
    e_insp, c_insp, dt_insp, r_insp = _sim_energy_cost("inspect_equipment", 6650.0, 1150.0, 2.2, 48.0)
    e_sched, c_sched, dt_sched, r_sched = _sim_energy_cost("schedule_maintenance", 5950.0, 1680.0, 3.5, 22.0)
    rep_stype = "replace_filter" if top_component == "filter" else "inspect_fan"
    e_rep, c_rep, dt_rep, r_rep = _sim_energy_cost(rep_stype, 5850.0, 1420.0, 2.5, 18.0)

    candidates: list[dict[str, Any]] = [
        {
            "option_code": "immediate_inspection",
            "title": f"Immediate Field Inspection ({top_component} focus)",
            "estimated_cost_usd": round(c_insp * 1.12, 2),  # rush callout premium
            "estimated_downtime_hours": round(max(1.0, dt_insp), 2),
            "estimated_energy_kwh": round(e_insp, 2),
            "estimated_residual_risk": round(min(99.0, r_insp * 0.85 * crit_mult * (0.8 + 0.4 * anomaly_rate)), 2),
            "required_technician_hours": 2.0,
            "is_deferred": False,
        },
        {
            "option_code": "scheduled_inspection",
            "title": "Scheduled Inspection & Preventive Tune-Up",
            "estimated_cost_usd": round(c_sched, 2),
            "estimated_downtime_hours": round(dt_sched, 2),
            "estimated_energy_kwh": round(e_sched, 2),
            "estimated_residual_risk": round(min(99.0, r_sched * crit_mult * (1.15 if urgent_deadline else 1.0)), 2),
            "required_technician_hours": 3.5,
            "is_deferred": True,
        },
        {
            "option_code": "component_replacement",
            "title": f"Planned Component Replacement / Overhaul ({top_component})",
            "estimated_cost_usd": round(c_rep + 350.0, 2),
            "estimated_downtime_hours": round(dt_rep + 0.5, 2),
            "estimated_energy_kwh": round(e_rep, 2),
            "estimated_residual_risk": round(min(99.0, r_rep * crit_mult * (0.9 + 0.2 * (1 - top_causal_plausibility))), 2),
            "required_technician_hours": 4.5,
            "is_deferred": False,
        },
        {
            "option_code": "continued_monitoring",
            "title": "Continued Telemetry Monitoring (Defer Intervention)",
            "estimated_cost_usd": round(base_cost_mon, 2),
            "estimated_downtime_hours": round(base_dt_mon, 2),
            "estimated_energy_kwh": round(base_energy_mon, 2),
            "estimated_residual_risk": round(min(99.0, base_risk_mon * crit_mult * (1.0 + anomaly_rate)), 2),
            "required_technician_hours": 0.5,
            "is_deferred": True,
        },
    ]

    # Normalize metrics to [0, 1] across candidate set for fair weighted multi-objective comparison
    def _norm_vals(key: str) -> list[float]:
        arr = [c[key] for c in candidates]
        lo, hi = min(arr), max(arr)
        span = (hi - lo) if (hi - lo) > 1e-9 else 1.0
        return [(v - lo) / span for v in arr]

    n_cost = _norm_vals("estimated_cost_usd")
    n_dt = _norm_vals("estimated_downtime_hours")
    n_en = _norm_vals("estimated_energy_kwh")
    n_risk = _norm_vals("estimated_residual_risk")

    w = payload.weights
    w_sum = (w.cost + w.downtime + w.energy + w.risk) or 1.0
    wc, wd, we, wr = w.cost / w_sum, w.downtime / w_sum, w.energy / w_sum, w.risk / w_sum

    for i, c in enumerate(candidates):
        violations: list[str] = []
        if c["estimated_cost_usd"] > payload.budget_limit_usd:
            violations.append(
                f"Estimated cost ${c['estimated_cost_usd']} exceeds budget limit ${payload.budget_limit_usd}."
            )
        if c["required_technician_hours"] > payload.max_technician_hours:
            violations.append(
                f"Required technician hours ({c['required_technician_hours']}h) exceeds limit ({payload.max_technician_hours}h)."
            )
        if urgent_deadline and c["option_code"] == "continued_monitoring" and payload.equipment_criticality in {"high", "critical"}:
            violations.append("Deferring action violates urgent deadline for high/critical asset.")

        c["feasible"] = len(violations) == 0
        c["violations"] = violations
        # Lower weighted score is better (minimization objective)
        c["score"] = round(wc * n_cost[i] + wd * n_dt[i] + we * n_en[i] + wr * n_risk[i], 4)

    # Solve exact binary selection MILP via Google OR-Tools (SCIP)
    solver = pywraplp.Solver.CreateSolver("SCIP")
    optimal_idx = None
    solver_used = "OR-Tools MILP (SCIP)"
    if solver is not None:
        x = [solver.BoolVar(f"opt_{i}") for i in range(len(candidates))]
        # Select exactly 1 option
        solver.Add(sum(x) == 1)
        # Budget and technician-hour constraints
        solver.Add(sum(x[i] * candidates[i]["estimated_cost_usd"] for i in range(len(candidates))) <= payload.budget_limit_usd)
        solver.Add(sum(x[i] * candidates[i]["required_technician_hours"] for i in range(len(candidates))) <= payload.max_technician_hours)
        if urgent_deadline and payload.equipment_criticality in {"high", "critical"}:
            for i, c in enumerate(candidates):
                if c["option_code"] == "continued_monitoring":
                    solver.Add(x[i] == 0)

        solver.Minimize(sum(x[i] * candidates[i]["score"] for i in range(len(candidates))))
        status_code = solver.Solve()
        if status_code == pywraplp.Solver.OPTIMAL:
            for i in range(len(candidates)):
                if x[i].solution_value() > 0.5:
                    optimal_idx = i
                    break

    # If no feasible option met strict constraints, rank all and select lowest penalty/score with explicit constraint notice
    ranked_indices = sorted(
        range(len(candidates)),
        key=lambda i: (not candidates[i]["feasible"], candidates[i]["score"]),
    )
    if optimal_idx is None:
        optimal_idx = ranked_indices[0]
        solver_used = "OR-Tools MILP (infeasible constraints -> fallback minimum-penalty ranking)"

    recommended_code = candidates[optimal_idx]["option_code"]

    run = MaintenanceOptimizationRun(
        equipment_id=eq.id,
        detection_run_id=det_run.id if det_run else None,
        causal_investigation_id=causal_inv.id if causal_inv else None,
        equipment_criticality=payload.equipment_criticality,
        maintenance_deadline=payload.maintenance_deadline,
        budget_limit_usd=payload.budget_limit_usd,
        max_technician_hours=payload.max_technician_hours,
        objective_weights={"cost": round(wc, 3), "downtime": round(wd, 3), "energy": round(we, 3), "risk": round(wr, 3)},
        solver_used=solver_used,
        recommended_option_code=recommended_code,
        approval_status="pending_human_approval",
        assumptions_and_estimates=[
            "All costs, downtime hours, energy figures, and residual risk scores are modeled ESTIMATES derived from Module 14 scenarios and asset criticality.",
            f"Criticality '{payload.equipment_criticality}' scales residual risk by {crit_mult}x.",
            f"Objective weights normalized to cost={wc:.2f}, downtime={wd:.2f}, energy={we:.2f}, risk={wr:.2f}.",
        ],
        safety_notice=(
            "HUMAN APPROVAL REQUIRED: PREVENTIQ AI never autonomously dispatches crews or controls HVAC equipment. "
            "A Facility Manager or Admin must approve a maintenance option before creating a work order."
        ),
        created_by=user_id,
    )
    db.add(run)
    db.flush()

    for rank_pos, idx in enumerate(ranked_indices, start=1):
        c = candidates[idx]
        is_opt = idx == optimal_idx
        if is_opt:
            explanation = (
                f"Ranked #1 (lowest weighted objective penalty {c['score']:.3f}) within budget "
                f"(${payload.budget_limit_usd}) and resource ({payload.max_technician_hours}h) constraints, "
                f"balancing estimated residual risk ({c['estimated_residual_risk']}) against cost (${c['estimated_cost_usd']})."
            )
        elif not c["feasible"]:
            explanation = f"Ranked #{rank_pos} (infeasible under constraints: {'; '.join(c['violations'])})."
        else:
            explanation = (
                f"Ranked #{rank_pos} (weighted penalty {c['score']:.3f}) — feasible, but higher combined "
                f"risk/cost/energy trade-off under current manager priorities than '{recommended_code}'."
            )

        db.add(
            MaintenanceOptimizationOption(
                optimization_run_id=run.id,
                option_code=c["option_code"],
                title=c["title"],
                estimated_cost_usd=c["estimated_cost_usd"],
                estimated_downtime_hours=c["estimated_downtime_hours"],
                estimated_energy_kwh=c["estimated_energy_kwh"],
                estimated_residual_risk=c["estimated_residual_risk"],
                required_technician_hours=c["required_technician_hours"],
                feasible_under_constraints=c["feasible"],
                constraint_violations=c["violations"],
                weighted_objective_score=c["score"],
                rank=rank_pos,
                is_solver_optimal=is_opt,
                ranking_explanation=explanation,
            )
        )

    governance_service.create_notification(
        db,
        category="approval_required",
        severity="info",
        title=f"Maintenance Plan Awaiting Approval — {eq.asset_id}",
        message=f"OR-Tools recommends '{recommended_code}' for {eq.name}. Manager approval required.",
        equipment_id=eq.id,
        target_role="Facility Manager",
        link_path="/optimizer",
    )
    db.commit()
    return get_optimization_run_or_404(db, run.id)


def get_optimization_run_or_404(db: Session, run_id: int) -> MaintenanceOptimizationRun:
    run = db.scalar(
        select(MaintenanceOptimizationRun)
        .options(joinedload(MaintenanceOptimizationRun.options))
        .where(MaintenanceOptimizationRun.id == run_id)
    )
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Optimization run not found.")
    run.options.sort(key=lambda o: o.rank)
    return run


def approve_optimization_run(
    db: Session,
    run_id: int,
    payload: ApproveOptimizationRequest,
    manager_user_id: int,
) -> MaintenanceOptimizationRun:
    run = get_optimization_run_or_404(db, run_id)
    chosen = payload.selected_option_code or run.recommended_option_code
    valid_codes = {o.option_code for o in run.options}
    if payload.decision == "approved" and chosen not in valid_codes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid option code '{chosen}'. Must be one of {sorted(valid_codes)}.",
        )

    run.approval_status = payload.decision
    run.approved_option_code = chosen if payload.decision == "approved" else None
    run.approved_by = manager_user_id
    run.approved_at = datetime.now(timezone.utc)
    governance_service.record_audit_log(
        db,
        module="optimizer",
        action=f"plan_{payload.decision}",
        entity_type="maintenance_optimization_run",
        entity_id=run.id,
        actor_user_id=manager_user_id,
        details={"selected_option": run.approved_option_code},
    )
    db.commit()
    return get_optimization_run_or_404(db, run.id)
