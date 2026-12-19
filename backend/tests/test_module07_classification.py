import io


def test_open_set_unknown_flagging_and_technician_ground_truth_confirmation(
    client, fm_headers, tech_headers
):
    eq_res = client.post(
        "/api/v1/equipment",
        headers=fm_headers,
        json={
            "asset_id": "AHU-OS-01",
            "name": "Open-Set AHU",
            "category": "AHU",
            "manufacturer": "Carrier",
            "model": "39HQ",
            "location": "North Wing",
            "installation_date": "2024-03-15",
        },
    )
    assert eq_res.status_code == 201
    eq_id = eq_res.json()["id"]

    # Row 1: known filter restriction signature
    # Row 2: extreme unfamiliar/unseen multi-sensor signature -> flagged unknown_requires_investigation
    csv_data = (
        "timestamp,supply_air_temp_c,return_air_humidity_rh,static_pressure_pa,airflow_cfm,fan_vibration_mms,supply_fan_speed_rpm,chw_valve_position_pct,ahu_power_kw\n"
        "2026-12-18T10:00:00Z,13.6,49.0,415.0,15400,1.5,1260,57.0,18.2\n"
        "2026-12-18T10:05:00Z,-12.0,98.0,950.0,2200,19.5,2400,99.0,42.0\n"
    )
    up_res = client.post(
        "/api/v1/ingestion/upload",
        headers=tech_headers,
        data={"equipment_id": str(eq_id)},
        files={"file": ("openset.csv", io.BytesIO(csv_data.encode("utf-8")), "text/csv")},
    )
    assert up_res.status_code == 201
    upload_id = up_res.json()["id"]

    det_res = client.post(
        "/api/v1/fault-detection/run",
        headers=tech_headers,
        json={"upload_id": upload_id},
    )
    assert det_res.status_code == 201
    det_id = det_res.json()["id"]

    inv_res = client.post(
        "/api/v1/classification/investigate",
        headers=tech_headers,
        json={
            "detection_run_id": det_id,
            "confidence_threshold": 0.60,
            "distance_multiplier": 1.45,
        },
    )
    assert inv_res.status_code == 201, inv_res.text
    cases = inv_res.json()
    assert len(cases) >= 1

    # Unfamiliar extreme pattern must be flagged as unknown_requires_investigation
    unknown_cases = client.get(
        f"/api/v1/classification/unknown-cases?equipment_id={eq_id}",
        headers=tech_headers,
    )
    assert unknown_cases.status_code == 200
    assert len(unknown_cases.json()) >= 1
    u_case = unknown_cases.json()[0]
    assert u_case["predicted_fault_category"] == "unknown_requires_investigation"
    assert u_case["is_open_set_unknown"] is True
    assert any("NOT zero-shot" in lim for lim in u_case["model_limitations"])

    # Technician confirms ground-truth fault separately from model prediction
    conf_res = client.post(
        f"/api/v1/classification/cases/{u_case['id']}/confirm",
        headers=tech_headers,
        json={
            "technician_confirmed_fault": "unknown_pattern_new_fault",
            "investigation_status": "unknown_archived",
            "technician_notes": "Novel simultaneous power + vibration surge observed on site.",
        },
    )
    assert conf_res.status_code == 200
    assert conf_res.json()["technician_confirmed_fault"] == "unknown_pattern_new_fault"
    assert conf_res.json()["predicted_fault_category"] == "unknown_requires_investigation"
