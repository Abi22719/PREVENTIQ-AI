import io


def test_causal_investigation_competing_hypotheses_and_technician_review(
    client, fm_headers, tech_headers
):
    eq_res = client.post(
        "/api/v1/equipment",
        headers=fm_headers,
        json={
            "asset_id": "AHU-CAUSAL-01",
            "name": "Causal Test AHU",
            "category": "AHU",
            "manufacturer": "Carrier",
            "model": "39HQ-15",
            "location": "South Wing",
            "installation_date": "2024-02-20",
            "components": [
                {"name": "Pre-Filter Bank", "component_type": "filter", "status": "warning"},
                {"name": "Supply Fan", "component_type": "fan", "status": "healthy"},
                {"name": "Cooling Coil", "component_type": "coil", "status": "healthy"},
                {"name": "Intake Damper", "component_type": "damper", "status": "healthy"},
                {"name": "CHW Valve", "component_type": "valve", "status": "healthy"},
                {"name": "Temp Sensor", "component_type": "sensor", "status": "healthy"},
            ],
        },
    )
    assert eq_res.status_code == 201
    eq_id = eq_res.json()["id"]

    # High pressure + low airflow + high power -> filter restriction pathway ranks high,
    # while competing hypotheses (damper, fan, coil, etc.) are also evaluated
    csv_data = (
        "timestamp,supply_air_temp_c,return_air_humidity_rh,static_pressure_pa,airflow_cfm,fan_vibration_mms,supply_fan_speed_rpm,chw_valve_position_pct,ahu_power_kw\n"
        "2026-12-18T12:00:00Z,13.8,49.0,420.0,15100,1.45,1210,56.0,18.4\n"
        "2026-12-18T12:05:00Z,13.9,49.2,430.0,14900,1.48,1215,56.5,18.7\n"
    )
    up_res = client.post(
        "/api/v1/ingestion/upload",
        headers=tech_headers,
        data={"equipment_id": str(eq_id)},
        files={"file": ("causal.csv", io.BytesIO(csv_data.encode("utf-8")), "text/csv")},
    )
    assert up_res.status_code == 201
    det_res = client.post(
        "/api/v1/fault-detection/run",
        headers=tech_headers,
        json={"upload_id": up_res.json()["id"]},
    )
    assert det_res.status_code == 201

    causal_res = client.post(
        "/api/v1/causal/investigate",
        headers=tech_headers,
        json={"equipment_id": eq_id, "detection_run_id": det_res.json()["id"]},
    )
    assert causal_res.status_code == 201, causal_res.text
    inv = causal_res.json()

    assert inv["rules_evaluated_count"] >= 6
    assert len(inv["hypotheses"]) >= 3
    assert "does NOT prove causation" in inv["non_causal_notice"]
    top_hyp = inv["hypotheses"][0]
    assert top_hyp["component_type"] == "filter"
    assert len(top_hyp["supporting_evidence"]) >= 1
    assert len(top_hyp["distinguishing_measurements"]) >= 1
    assert len(top_hyp["assumptions"]) >= 1

    # Technician confirms top hypothesis and rejects a competing one
    conf = client.post(
        f"/api/v1/causal/hypotheses/{top_hyp['id']}/review",
        headers=tech_headers,
        json={"technician_status": "confirmed", "technician_comment": "Verified clogged pre-filter."},
    )
    assert conf.status_code == 200
    assert conf.json()["technician_status"] == "confirmed"

    rej = client.post(
        f"/api/v1/causal/hypotheses/{inv['hypotheses'][1]['id']}/review",
        headers=tech_headers,
        json={"technician_status": "rejected", "technician_comment": "Ruled out after inspection."},
    )
    assert rej.status_code == 200
    assert rej.json()["technician_status"] == "rejected"
