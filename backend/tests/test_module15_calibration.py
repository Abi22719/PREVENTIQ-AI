import io


def test_simulation_calibration_and_independent_validation_separation(
    client, fm_headers, tech_headers
):
    eq_res = client.post(
        "/api/v1/equipment",
        headers=fm_headers,
        json={
            "asset_id": "AHU-CAL-01",
            "name": "Calibration Test AHU",
            "category": "AHU",
            "manufacturer": "Trane",
            "model": "CSAA",
            "location": "Plant 4",
            "installation_date": "2024-06-01",
        },
    )
    assert eq_res.status_code == 201
    eq_id = eq_res.json()["id"]

    # Calibration dataset (historical window)
    cal_csv = (
        "timestamp,supply_fan_speed_rpm,ahu_power_kw\n"
        "2026-12-10T08:00:00Z,1000,12.0\n"
        "2026-12-10T08:05:00Z,1100,14.0\n"
        "2026-12-10T08:10:00Z,1200,16.0\n"
        "2026-12-10T08:15:00Z,1300,18.0\n"
    )
    up_cal = client.post(
        "/api/v1/ingestion/upload",
        headers=tech_headers,
        data={"equipment_id": str(eq_id)},
        files={"file": ("cal.csv", io.BytesIO(cal_csv.encode("utf-8")), "text/csv")},
    )
    assert up_cal.status_code == 201
    cal_upload_id = up_cal.json()["id"]

    # Independent validation dataset (well-matched window)
    val_good_csv = (
        "timestamp,supply_fan_speed_rpm,ahu_power_kw\n"
        "2026-12-12T08:00:00Z,1050,13.1\n"
        "2026-12-12T08:05:00Z,1150,15.0\n"
        "2026-12-12T08:10:00Z,1250,17.1\n"
    )
    up_val_good = client.post(
        "/api/v1/ingestion/upload",
        headers=tech_headers,
        data={"equipment_id": str(eq_id)},
        files={"file": ("val_good.csv", io.BytesIO(val_good_csv.encode("utf-8")), "text/csv")},
    )
    assert up_val_good.status_code == 201
    val_good_id = up_val_good.json()["id"]

    # Independent validation dataset with severe drift (poor_performance)
    val_bad_csv = (
        "timestamp,supply_fan_speed_rpm,ahu_power_kw\n"
        "2026-12-15T08:00:00Z,1050,24.5\n"
        "2026-12-15T08:05:00Z,1150,27.0\n"
        "2026-12-15T08:10:00Z,1250,29.5\n"
    )
    up_val_bad = client.post(
        "/api/v1/ingestion/upload",
        headers=tech_headers,
        data={"equipment_id": str(eq_id)},
        files={"file": ("val_bad.csv", io.BytesIO(val_bad_csv.encode("utf-8")), "text/csv")},
    )
    assert up_val_bad.status_code == 201
    val_bad_id = up_val_bad.json()["id"]

    # Fit calibration on cal_upload_id
    cal_res = client.post(
        "/api/v1/calibration/calibrate",
        headers=fm_headers,
        json={
            "equipment_id": eq_id,
            "calibration_upload_id": cal_upload_id,
            "target_sensor": "ahu_power_kw",
            "driver_sensor": "supply_fan_speed_rpm",
        },
    )
    assert cal_res.status_code == 201, cal_res.text
    cal_id = cal_res.json()["id"]

    # Reject validating on the exact same upload used for calibration
    same_ds = client.post(
        "/api/v1/calibration/validate",
        headers=tech_headers,
        json={
            "equipment_id": eq_id,
            "validation_upload_id": cal_upload_id,
            "target_sensor": "ahu_power_kw",
            "calibration_version_id": cal_id,
        },
    )
    assert same_ds.status_code == 400
    assert "Independent validation violation" in same_ds.json()["detail"]

    # Validate on separate good dataset -> acceptable
    rep_good = client.post(
        "/api/v1/calibration/validate",
        headers=tech_headers,
        json={
            "equipment_id": eq_id,
            "validation_upload_id": val_good_id,
            "target_sensor": "ahu_power_kw",
            "calibration_version_id": cal_id,
            "driver_sensor": "supply_fan_speed_rpm",
        },
    )
    assert rep_good.status_code == 201, rep_good.text
    assert rep_good.json()["validation_status"] == "acceptable"
    assert rep_good.json()["independent_split_verified"] is True
    assert rep_good.json()["mae"] < 0.5

    # Validate on separate drifted dataset -> poor_performance flagged
    rep_bad = client.post(
        "/api/v1/calibration/validate",
        headers=tech_headers,
        json={
            "equipment_id": eq_id,
            "validation_upload_id": val_bad_id,
            "target_sensor": "ahu_power_kw",
            "calibration_version_id": cal_id,
            "driver_sensor": "supply_fan_speed_rpm",
        },
    )
    assert rep_bad.status_code == 201
    assert rep_bad.json()["validation_status"] == "poor_performance"
