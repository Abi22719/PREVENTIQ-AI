def test_ortools_optimizer_constraints_weights_and_human_approval_gate(
    client, fm_headers, tech_headers
):
    eq_res = client.post(
        "/api/v1/equipment",
        headers=fm_headers,
        json={
            "asset_id": "AHU-OPT-01",
            "name": "Optimizer Test AHU",
            "category": "AHU",
            "manufacturer": "Trane",
            "model": "CSAA-60",
            "location": "Main Tower",
            "installation_date": "2024-03-01",
        },
    )
    assert eq_res.status_code == 201
    eq_id = eq_res.json()["id"]

    # Run OR-Tools optimizer with strict budget & hours
    opt_res = client.post(
        "/api/v1/optimizer/run",
        headers=tech_headers,
        json={
            "equipment_id": eq_id,
            "equipment_criticality": "critical",
            "budget_limit_usd": 1400.0,
            "max_technician_hours": 3.0,
            "weights": {"cost": 0.2, "downtime": 0.2, "energy": 0.2, "risk": 0.4},
        },
    )
    assert opt_res.status_code == 201, opt_res.text
    opt = opt_res.json()
    assert "OR-Tools" in opt["solver_used"]
    assert opt["approval_status"] == "pending_human_approval"
    assert len(opt["options"]) == 4
    assert "never autonomously" in opt["safety_notice"].lower()

    # Work order creation MUST fail before manager approval
    wo_blocked = client.post(
        "/api/v1/operations/work-orders",
        headers=fm_headers,
        json={
            "equipment_id": eq_id,
            "optimization_run_id": opt["id"],
            "suspected_issue": "Filter pressure high",
            "recommended_action": "Inspect filter",
            "priority": "high",
            "due_date": "2026-12-25",
        },
    )
    assert wo_blocked.status_code == 400
    assert "Manager approval is required" in wo_blocked.json()["detail"]

    # Technician cannot approve optimization plan
    tech_app = client.post(
        f"/api/v1/optimizer/runs/{opt['id']}/approve",
        headers=tech_headers,
        json={"decision": "approved"},
    )
    assert tech_app.status_code == 403

    # Facility Manager approves plan
    fm_app = client.post(
        f"/api/v1/optimizer/runs/{opt['id']}/approve",
        headers=fm_headers,
        json={"decision": "approved", "selected_option_code": opt["recommended_option_code"]},
    )
    assert fm_app.status_code == 200
    assert fm_app.json()["approval_status"] == "approved"
