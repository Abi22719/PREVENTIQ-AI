def test_continuous_learning_verification_retraining_admin_deploy_and_rollback(
    client, admin_headers, fm_headers, tech_headers
):
    eq_res = client.post(
        "/api/v1/equipment",
        headers=fm_headers,
        json={
            "asset_id": "AHU-LEARN-01",
            "name": "Learning Test AHU",
            "category": "AHU",
            "manufacturer": "Trane",
            "model": "CSAA-70",
            "location": "North Plant",
            "installation_date": "2024-01-01",
        },
    )
    assert eq_res.status_code == 201
    eq_id = eq_res.json()["id"]

    # Submit 3 feedback records (initially unverified ground truth!)
    fb_ids = []
    samples = [
        ("filter_restriction", "filter_restriction", {"static_pressure_pa": 420.0}, {"static_pressure_pa": 310.0}),
        ("fan_degradation", "fan_degradation", {"fan_vibration_mms": 5.2}, {"fan_vibration_mms": 1.4}),
        ("filter_restriction", "normal", {"static_pressure_pa": 315.0}, {"static_pressure_pa": 314.0}),
    ]
    for pred, found, before_r, after_r in samples:
        fb_res = client.post(
            "/api/v1/learning/feedback",
            headers=tech_headers,
            json={
                "equipment_id": eq_id,
                "recommendation_decision": "accepted",
                "original_predicted_fault": pred,
                "technician_confirmed_fault": found,
                "maintenance_action_taken": "Inspected & serviced unit",
                "before_readings": before_r,
                "after_readings": after_r,
                "outcome_status": "auto",
            },
        )
        assert fb_res.status_code == 201, fb_res.text
        fb_data = fb_res.json()
        assert fb_data["is_ground_truth_verified"] is False
        fb_ids.append(fb_data["id"])

    # Unverified feedback must NOT be used for controlled retraining yet
    blocked_retrain = client.post(
        "/api/v1/learning/retrain",
        headers=fm_headers,
        json={"equipment_id": eq_id, "trigger_reason": "Attempt before verification"},
    )
    assert blocked_retrain.status_code == 400
    assert "verified ground-truth feedback" in blocked_retrain.json()["detail"]

    # Manager verifies the 3 feedback records as ground truth
    for i, fb_id in enumerate(fb_ids):
        ver = client.post(
            f"/api/v1/learning/feedback/{fb_id}/verify",
            headers=fm_headers,
            json={"verified_fault_label": samples[i][1]},
        )
        assert ver.status_code == 200
        assert ver.json()["is_ground_truth_verified"] is True

    # Dashboard now computes verified rates (1 false alarm out of 3 predicted faults)
    dash = client.get("/api/v1/learning/dashboard", headers=tech_headers)
    assert dash.status_code == 200
    d_json = dash.json()
    assert d_json["sufficient_labels_for_rates"] is True
    assert d_json["verified_ground_truth_count"] >= 3
    assert d_json["false_alarm_rate"] is not None

    # Controlled retraining produces a candidate model awaiting Admin approval
    retrain = client.post(
        "/api/v1/learning/retrain",
        headers=fm_headers,
        json={"trigger_reason": "Verified field outcome update"},
    )
    assert retrain.status_code == 201, retrain.text
    r_data = retrain.json()
    assert r_data["deployment_status"] == "awaiting_admin_approval"
    assert r_data["evaluation_passed"] is True

    # Non-Admin (Facility Manager) CANNOT deploy candidate model
    fm_deploy = client.post(
        f"/api/v1/learning/retrain/{r_data['id']}/decision",
        headers=fm_headers,
        json={"decision": "deploy"},
    )
    assert fm_deploy.status_code == 403

    # Admin approves deployment -> candidate becomes active
    admin_deploy = client.post(
        f"/api/v1/learning/retrain/{r_data['id']}/decision",
        headers=admin_headers,
        json={"decision": "deploy", "admin_notes": "Holdout metrics verified."},
    )
    assert admin_deploy.status_code == 200
    assert admin_deploy.json()["deployment_status"] == "deployed"

    # Admin rolls back to previous active model
    rb = client.post(
        f"/api/v1/learning/retrain/{r_data['id']}/rollback?notes=Safety+rollback+test",
        headers=admin_headers,
    )
    assert rb.status_code == 200
    assert rb.json()["deployment_status"] == "rolled_back"
