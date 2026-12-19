import io


def test_complete_end_to_end_preventiq_workflow_modules_01_to_18(
    client, admin_headers, fm_headers, tech_headers
):
    # 1. Manager logs in (token verified via /auth/me)
    me_fm = client.get("/api/v1/auth/me", headers=fm_headers)
    assert me_fm.status_code == 200
    assert me_fm.json()["role"]["name"] == "Facility Manager"

    # 2. Register an HVAC asset
    eq_res = client.post(
        "/api/v1/equipment",
        headers=fm_headers,
        json={
            "asset_id": "AHU-E2E-01",
            "name": "End-to-End Integration AHU",
            "category": "AHU",
            "manufacturer": "Trane",
            "model": "CSAA-050",
            "location": "Main Building Roof",
            "installation_date": "2024-01-15",
            "components": [
                {"name": "MERV-13 Filter Bank", "component_type": "filter", "status": "warning"},
                {"name": "Supply Centrifugal Fan", "component_type": "fan", "status": "healthy"},
                {"name": "Cooling Coil", "component_type": "coil", "status": "healthy"},
            ],
        },
    )
    assert eq_res.status_code == 201, eq_res.text
    eq_id = eq_res.json()["id"]

    # 3 & 4. Upload & validate sensor dataset (Module 03 preview -> import)
    rows = [
        "timestamp,supply_air_temp_c,return_air_humidity_rh,static_pressure_pa,airflow_cfm,fan_vibration_mms,supply_fan_speed_rpm,chw_valve_position_pct,ahu_power_kw"
    ]
    for i in range(16):
        hr = 8 + (i * 5) // 60
        mn = (i * 5) % 60
        # Progressive filter restriction signature in last 4 samples
        p = 315.0 if i < 12 else 415.0 + (i - 12) * 8.0
        f = 18600.0 if i < 12 else 15100.0 - (i - 12) * 200.0
        kw = 15.3 if i < 12 else 18.4 + (i - 12) * 0.3
        rows.append(f"2026-12-19T{hr:02d}:{mn:02d}:00Z,13.6,49.0,{p},{f},1.48,1205,56.5,{kw}")
    csv_bytes = ("\n".join(rows) + "\n").encode("utf-8")

    prev_res = client.post(
        "/api/v1/ingestion/preview",
        headers=tech_headers,
        data={"equipment_id": str(eq_id)},
        files={"file": ("e2e_ahu.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert prev_res.status_code == 200
    preview_id = prev_res.json()["preview_upload_id"]
    assert prev_res.json()["can_import"] is True

    imp_res = client.post(f"/api/v1/ingestion/import/{preview_id}", headers=tech_headers)
    assert imp_res.status_code == 200
    upload_id = imp_res.json()["id"]

    # 5. Calculate data quality (Module 04) + feature engineering (Module 05)
    q_res = client.post(f"/api/v1/quality/analyze/{upload_id}", headers=tech_headers)
    assert q_res.status_code == 201
    assert q_res.json()["overall_score"] > 50

    pipe_res = client.post(
        "/api/v1/preprocessing/pipelines",
        headers=fm_headers,
        json={"name": "E2E-Pipeline-5min", "equipment_id": eq_id},
    )
    assert pipe_res.status_code == 201
    prep_run = client.post(
        "/api/v1/preprocessing/run",
        headers=tech_headers,
        json={"pipeline_id": pipe_res.json()["id"], "upload_id": upload_id, "mode": "train"},
    )
    assert prep_run.status_code == 201

    # 6. AI detects abnormal patterns (Module 06)
    det_res = client.post(
        "/api/v1/fault-detection/run",
        headers=tech_headers,
        json={"upload_id": upload_id},
    )
    assert det_res.status_code == 201
    det_id = det_res.json()["id"]
    assert det_res.json()["anomaly_count"] >= 1

    # 7. Investigate possible faults (Modules 07, 09, 10, 11, 12)
    cases = client.post(
        "/api/v1/classification/investigate",
        headers=tech_headers,
        json={"detection_run_id": det_id},
    )
    assert cases.status_code == 201
    assert len(cases.json()) >= 1

    shap_rep = client.post(
        "/api/v1/explainability/generate",
        headers=tech_headers,
        json={"detection_run_id": det_id},
    )
    assert shap_rep.status_code == 201

    causal = client.post(
        "/api/v1/causal/investigate",
        headers=tech_headers,
        json={"equipment_id": eq_id, "detection_run_id": det_id},
    )
    assert causal.status_code == 201

    bayes = client.post(
        "/api/v1/bayesian/sessions",
        headers=tech_headers,
        json={"equipment_id": eq_id, "detection_run_id": det_id},
    )
    assert bayes.status_code == 201

    # 8. Forecasting estimates future trends (Module 08)
    fc = client.post(
        "/api/v1/forecasting/run",
        headers=tech_headers,
        json={
            "equipment_id": eq_id,
            "upload_id": upload_id,
            "target_sensor": "static_pressure_pa",
            "horizon_steps": 6,
            "step_minutes": 15,
        },
    )
    assert fc.status_code == 201

    # 9. Digital twin displays equipment state (Module 13)
    twin = client.post(
        f"/api/v1/digital-twin/{eq_id}/sync",
        headers=tech_headers,
        json={"upload_id": upload_id, "stale_after_hours": 48},
    )
    assert twin.status_code == 200
    assert "static_pressure_pa" in twin.json()["measured_values"]

    # 10. Simulator compares scenarios (Module 14)
    sim = client.post(
        "/api/v1/simulator/compare",
        headers=tech_headers,
        json={"equipment_id": eq_id, "horizon_days": 30},
    )
    assert sim.status_code == 201
    assert len(sim.json()) == 5

    # 11 & 12. Optimizer recommends actions & Manager approves plan (Module 16)
    opt = client.post(
        "/api/v1/optimizer/run",
        headers=tech_headers,
        json={"equipment_id": eq_id, "detection_run_id": det_id, "budget_limit_usd": 3000.0},
    )
    assert opt.status_code == 201
    opt_id = opt.json()["id"]

    app_opt = client.post(
        f"/api/v1/optimizer/runs/{opt_id}/approve",
        headers=fm_headers,
        json={"decision": "approved"},
    )
    assert app_opt.status_code == 200
    assert app_opt.json()["approval_status"] == "approved"

    # 13. Manager creates/approves/assigns work order & Technician records findings (Module 17)
    wo = client.post(
        "/api/v1/operations/work-orders",
        headers=fm_headers,
        json={
            "equipment_id": eq_id,
            "optimization_run_id": opt_id,
            "suspected_issue": "Filter restriction detected in E2E run",
            "recommended_action": "Replace MERV-13 filter bank",
            "priority": "high",
            "due_date": "2026-12-28",
        },
    )
    assert wo.status_code == 201
    wo_id = wo.json()["id"]

    client.post(
        f"/api/v1/operations/work-orders/{wo_id}/manager-action",
        headers=fm_headers,
        json={"action": "approve"},
    )
    tech_list = client.get("/api/v1/operations/technicians", headers=fm_headers).json()
    client.post(
        f"/api/v1/operations/work-orders/{wo_id}/manager-action",
        headers=fm_headers,
        json={"action": "assign", "assigned_technician_id": tech_list[0]["user_id"]},
    )
    done_wo = client.patch(
        f"/api/v1/operations/work-orders/{wo_id}/technician-update",
        headers=tech_headers,
        json={
            "status": "Completed",
            "technician_notes": "Replaced clogged filter bank.",
            "findings": "Confirmed filter_restriction.",
        },
    )
    assert done_wo.status_code == 200
    assert done_wo.json()["status"] == "Completed"

    # 14 & 15. Verify outcome & Continuous learning dashboard updates (Module 18)
    fb = client.post(
        "/api/v1/learning/feedback",
        headers=tech_headers,
        json={
            "equipment_id": eq_id,
            "work_order_id": wo_id,
            "recommendation_decision": "accepted",
            "original_predicted_fault": "filter_restriction",
            "technician_confirmed_fault": "filter_restriction",
            "maintenance_action_taken": "Replaced filter bank",
            "before_readings": {"static_pressure_pa": 439.0},
            "after_readings": {"static_pressure_pa": 312.0},
            "outcome_status": "auto",
        },
    )
    assert fb.status_code == 201
    assert fb.json()["outcome_status"] == "improved"

    ver = client.post(
        f"/api/v1/learning/feedback/{fb.json()['id']}/verify",
        headers=fm_headers,
        json={"verified_fault_label": "filter_restriction"},
    )
    assert ver.status_code == 200

    dash = client.get("/api/v1/learning/dashboard", headers=tech_headers)
    assert dash.status_code == 200
    assert dash.json()["verified_ground_truth_count"] >= 1

    # Verify unified Equipment Lifecycle Hub + Notifications + System Audit Logs
    detail = client.get(f"/api/v1/equipment/{eq_id}", headers=fm_headers).json()
    assert detail["lifecycle_summary"]["latest_optimization_status"] == "approved"
    assert detail["lifecycle_summary"]["verified_outcomes_count"] >= 1

    notifs = client.get("/api/v1/notifications", headers=fm_headers).json()
    assert len(notifs) >= 1

    audits = client.get("/api/v1/audit-logs", headers=admin_headers).json()
    assert len(audits) >= 1
