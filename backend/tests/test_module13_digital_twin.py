import io


def test_digital_twin_template_sync_separated_values_and_warnings(
    client, fm_headers, tech_headers
):
    eq_res = client.post(
        "/api/v1/equipment",
        headers=fm_headers,
        json={
            "asset_id": "AHU-TWIN-01",
            "name": "Digital Twin AHU",
            "category": "AHU",
            "manufacturer": "Trane",
            "model": "CSAA-40",
            "location": "East Roof",
            "installation_date": "2024-05-01",
            "components": [
                {"name": "Main Filter", "component_type": "filter", "status": "healthy"},
                {"name": "Supply Fan", "component_type": "fan", "status": "healthy"},
            ],
        },
    )
    assert eq_res.status_code == 201
    eq_id = eq_res.json()["id"]

    # Initial twin before sync
    twin0 = client.get(f"/api/v1/digital-twin/{eq_id}", headers=tech_headers)
    assert twin0.status_code == 200
    assert twin0.json()["sync_status"] == "never_synced"
    assert "NOT a validated physical replica" in twin0.json()["software_twin_disclaimer"]

    # Upload sensor data & sync twin
    csv_data = (
        "timestamp,supply_air_temp_c,static_pressure_pa,airflow_cfm,supply_fan_speed_rpm,ahu_power_kw\n"
        "2026-12-18T10:00:00Z,13.6,340.0,18500,1190,15.8\n"
    )
    up_res = client.post(
        "/api/v1/ingestion/upload",
        headers=tech_headers,
        data={"equipment_id": str(eq_id)},
        files={"file": ("twin_sync.csv", io.BytesIO(csv_data.encode("utf-8")), "text/csv")},
    )
    assert up_res.status_code == 201

    sync_res = client.post(
        f"/api/v1/digital-twin/{eq_id}/sync",
        headers=tech_headers,
        json={"upload_id": up_res.json()["id"], "stale_after_hours": 1.0},
    )
    assert sync_res.status_code == 200, sync_res.text
    twin1 = sync_res.json()

    assert twin1["last_synced_at"] is not None
    assert "supply_air_temp_c" in twin1["measured_values"]
    assert "airflow_capacity_ratio" in twin1["estimated_values"]
    assert "expected_fan_power_kw_affinity" in twin1["simulated_values"]
    assert twin1["sync_status"] == "stale_out_of_sync"
    assert len(twin1["sync_warnings"]) >= 1
