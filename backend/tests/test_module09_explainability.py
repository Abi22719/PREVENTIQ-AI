import io


def test_shap_explainability_reliability_panel_and_disagreement_tracking(
    client, fm_headers, tech_headers
):
    eq_res = client.post(
        "/api/v1/equipment",
        headers=fm_headers,
        json={
            "asset_id": "AHU-EXP-01",
            "name": "Explainability Test AHU",
            "category": "AHU",
            "manufacturer": "Trane",
            "model": "CSAA",
            "location": "Plant 3",
            "installation_date": "2024-06-01",
        },
    )
    assert eq_res.status_code == 201
    eq_id = eq_res.json()["id"]

    csv_data = (
        "timestamp,supply_air_temp_c,return_air_humidity_rh,static_pressure_pa,airflow_cfm,fan_vibration_mms,supply_fan_speed_rpm,chw_valve_position_pct,ahu_power_kw\n"
        "2026-12-18T08:00:00Z,13.5,48.5,314.0,18600,1.45,1190,56.0,15.2\n"
        "2026-12-18T08:05:00Z,13.6,49.0,420.0,15200,1.52,1265,57.0,18.4\n"
    )
    up_res = client.post(
        "/api/v1/ingestion/upload",
        headers=tech_headers,
        data={"equipment_id": str(eq_id)},
        files={"file": ("exp.csv", io.BytesIO(csv_data.encode("utf-8")), "text/csv")},
    )
    assert up_res.status_code == 201
    upload_id = up_res.json()["id"]

    client.post(f"/api/v1/quality/analyze/{upload_id}", headers=tech_headers)
    det_res = client.post(
        "/api/v1/fault-detection/run",
        headers=tech_headers,
        json={"upload_id": upload_id},
    )
    assert det_res.status_code == 201
    det_id = det_res.json()["id"]

    # Create & confirm an investigation case to exercise false-alarm/feedback tracking
    cases = client.post(
        "/api/v1/classification/investigate",
        headers=tech_headers,
        json={"detection_run_id": det_id},
    ).json()
    if cases:
        client.post(
            f"/api/v1/classification/cases/{cases[0]['id']}/confirm",
            headers=tech_headers,
            json={
                "technician_confirmed_fault": "filter_restriction",
                "investigation_status": "confirmed",
            },
        )

    exp_res = client.post(
        "/api/v1/explainability/generate",
        headers=tech_headers,
        json={"detection_run_id": det_id},
    )
    assert exp_res.status_code == 201, exp_res.text
    rep = exp_res.json()

    assert len(rep["global_feature_importance"]) == 8
    assert len(rep["local_explanations"]) >= 1
    assert "Does NOT prove physical causation" in rep["non_causal_disclaimer"] or "does not prove physical causation" in rep["non_causal_disclaimer"].lower()
    assert "model_confidence_avg" in rep["reliability_panel"]
    assert "data_quality_score" in rep["reliability_panel"]
    assert "measured_performance" in rep["reliability_panel"]
    assert rep["evaluation_metrics"]["evaluated_on_labeled_data"] is True
    assert rep["feedback_tracking"]["verified_label_count"] >= 1
