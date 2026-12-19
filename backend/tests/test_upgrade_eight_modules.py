import io


def _create_equipment_and_ingest_csv(client, fm_headers) -> int:
    eq_resp = client.post(
        "/api/v1/equipment",
        headers=fm_headers,
        json={
            "asset_id": "AHU-UPG-01",
            "name": "Upgrade Test Supply AHU",
            "category": "AHU",
            "manufacturer": "Trane",
            "model": "CSAA-080",
            "location": "North Plant Room",
            "installation_date": "2024-02-01",
            "operating_status": "operational",
        },
    )
    assert eq_resp.status_code == 201, eq_resp.text
    equipment_id = eq_resp.json()["id"]

    # Add a frozen sensor + elevated differential pressure / energy readings
    csv_lines = [
        "timestamp,supply_air_temp,filter_diff_pressure,fan_vibration,energy_kw,frozen_duct_temp",
        "2026-12-18T08:00:00Z,14.2,240.0,2.1,18.5,21.0",
        "2026-12-18T08:15:00Z,14.4,310.0,2.3,19.1,21.0",
        "2026-12-18T08:30:00Z,14.6,390.0,2.6,21.4,21.0",
        "2026-12-18T08:45:00Z,14.9,470.0,3.2,24.8,21.0",
        "2026-12-18T09:00:00Z,15.3,540.0,4.1,27.2,21.0",
        "2026-12-18T09:15:00Z,15.6,590.0,5.2,29.5,21.0",
        "2026-12-18T09:30:00Z,16.0,630.0,6.4,31.0,21.0",
        "2026-12-18T09:45:00Z,16.2,660.0,7.8,33.4,21.0",
    ]
    csv_bytes = ("\n".join(csv_lines)).encode("utf-8")
    up_resp = client.post(
        "/api/v1/ingestion/upload",
        headers=fm_headers,
        data={"equipment_id": str(equipment_id)},
        files={"file": ("ahu_upgrade_test.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert up_resp.status_code == 201, up_resp.text
    upload_id = up_resp.json()["id"]

    # Run baseline Fault Detection so Investigation Agent, What-If, and Early Warning have anomaly telemetry
    fd_resp = client.post(
        "/api/v1/fault-detection/run",
        headers=fm_headers,
        json={"upload_id": upload_id, "use_cleaned_data": True},
    )
    assert fd_resp.status_code == 201, fd_resp.text
    return equipment_id


def test_eight_intelligence_modules_end_to_end(client, admin_headers, fm_headers, tech_headers):
    equipment_id = _create_equipment_and_ingest_csv(client, fm_headers)

    # Module 5: Equipment Health History & Failure Memory
    hist_resp = client.get(f"/api/v1/health-history/{equipment_id}", headers=tech_headers)
    assert hist_resp.status_code == 200, hist_resp.text
    hist_data = hist_resp.json()
    assert hist_data["equipment_id"] == equipment_id
    assert hist_data["total_timeline_events"] >= 1
    assert "confirmed" in hist_data["memory_distinction_note"].lower()

    # Module 1: AI Failure Investigation Agent
    inv_resp = client.post(
        "/api/v1/investigation-agent/investigate",
        headers=tech_headers,
        json={"equipment_id": equipment_id},
    )
    assert inv_resp.status_code == 201, inv_resp.text
    inv_data = inv_resp.json()
    assert inv_data["equipment_id"] == equipment_id
    assert "hypothesis" in inv_data["hypothesis_disclaimer"].lower()
    assert isinstance(inv_data["missing_evidence"], list)
    assert isinstance(inv_data["recommended_inspections"], list)

    list_inv = client.get("/api/v1/investigation-agent/reports", headers=tech_headers)
    assert list_inv.status_code == 200
    assert len(list_inv.json()) >= 1

    # Module 2: What-If Decision Intelligence
    what_if_resp = client.post(
        "/api/v1/what-if/evaluate",
        headers=fm_headers,
        json={
            "equipment_id": equipment_id,
            "horizon_days": 30,
            "delay_days": 14,
            "operating_temp_increase_c": 2.5,
            "electricity_rate_per_kwh": 0.14,
        },
    )
    assert what_if_resp.status_code == 200, what_if_resp.text
    wi_data = what_if_resp.json()
    assert len(wi_data["scenarios"]) >= 4
    assert all(s["is_simulated"] is True for s in wi_data["scenarios"])
    assert "simulated" in wi_data["simulation_notice"].lower()

    # Module 3: Energy & Carbon Intelligence
    cfg_resp = client.put(
        "/api/v1/energy-carbon/configs",
        headers=admin_headers,
        json={
            "region_name": "US Grid Average",
            "emission_factor_kg_co2e_per_kwh": 0.39,
            "source_reference": "EPA eGRID Baseline",
            "electricity_tariff_per_kwh": 0.15,
        },
    )
    assert cfg_resp.status_code == 200, cfg_resp.text
    cfg_id = cfg_resp.json()["id"]

    eng_resp = client.post(
        "/api/v1/energy-carbon/analyze",
        headers=fm_headers,
        json={
            "equipment_id": equipment_id,
            "period_granularity": "daily",
            "operating_hours_per_day": 14,
            "emission_config_id": cfg_id,
        },
    )
    assert eng_resp.status_code == 201, eng_resp.text
    eng_data = eng_resp.json()
    assert eng_data["total_energy_kwh"] > 0
    assert eng_data["estimated_carbon_kg_co2e"] > 0
    assert eng_data["is_estimated"] is True

    cmp_resp = client.get("/api/v1/energy-carbon/equipment-comparison", headers=tech_headers)
    assert cmp_resp.status_code == 200
    assert any(item["equipment_id"] == equipment_id for item in cmp_resp.json())

    # Module 4: Sensor Failure vs Equipment Failure Intelligence
    diag_resp = client.post(
        "/api/v1/sensor-diagnostics/analyze",
        headers=tech_headers,
        json={"equipment_id": equipment_id},
    )
    assert diag_resp.status_code == 201, diag_resp.text
    diag_items = diag_resp.json()
    assert len(diag_items) >= 4
    frozen_assess = [d for d in diag_items if d["sensor_name"] == "frozen_duct_temp"]
    assert frozen_assess and frozen_assess[0]["failure_classification"] == "faulty_sensor"

    # Module 6: Early Warning & Risk Escalation
    ew_cfg_resp = client.put(
        "/api/v1/early-warnings/configs",
        headers=fm_headers,
        json={
            "equipment_id": equipment_id,
            "criticality": "critical",
            "attention_anomaly_rate": 0.05,
            "warning_anomaly_rate": 0.15,
            "critical_anomaly_rate": 0.25,
            "trend_slope_threshold": 0.15,
            "repeated_anomaly_window_count": 3,
        },
    )
    assert ew_cfg_resp.status_code == 200, ew_cfg_resp.text

    ew_eval_resp = client.post(
        "/api/v1/early-warnings/evaluate",
        headers=tech_headers,
        json={"equipment_id": equipment_id},
    )
    assert ew_eval_resp.status_code == 201, ew_eval_resp.text
    alert = ew_eval_resp.json()
    assert alert["warning_level"] in {"NORMAL", "ATTENTION", "WARNING", "CRITICAL"}

    ack_resp = client.post(f"/api/v1/early-warnings/alerts/{alert['id']}/acknowledge", headers=tech_headers)
    assert ack_resp.status_code == 200
    assert ack_resp.json()["alert_status"] == "acknowledged"

    # Module 7: Technician AI Copilot
    docs_resp = client.get("/api/v1/copilot/docs", headers=tech_headers)
    assert docs_resp.status_code == 200
    assert len(docs_resp.json()) >= 5

    ask_resp = client.post(
        "/api/v1/copilot/ask",
        headers=tech_headers,
        json={
            "equipment_id": equipment_id,
            "question": "Why was this filter pressure flagged and what should I inspect?",
        },
    )
    assert ask_resp.status_code == 201, ask_resp.text
    conv = ask_resp.json()
    assistant_msgs = [m for m in conv["messages"] if m["role"] == "assistant"]
    assert len(assistant_msgs) == 1
    sr = assistant_msgs[0]["structured_response"]
    assert "problem_summary" in sr
    assert len(sr["document_references"]) >= 1

    fb_resp = client.post(
        f"/api/v1/copilot/messages/{assistant_msgs[0]['id']}/feedback",
        headers=tech_headers,
        json={
            "technician_feedback": "helpful",
            "technician_observation": "Inspected pre-filter bank; differential pressure gauge confirmed loading.",
        },
    )
    assert fb_resp.status_code == 200
    assert fb_resp.json()["technician_feedback"] == "helpful"

    # Module 8: Edge & Offline Intelligence
    gw_resp = client.get("/api/v1/edge/gateways", headers=tech_headers)
    assert gw_resp.status_code == 200
    gw_id = gw_resp.json()[0]["id"]

    # Toggle offline
    off_resp = client.put(
        f"/api/v1/edge/gateways/{gw_id}/connectivity",
        headers=tech_headers,
        json={"connectivity_status": "offline", "internet_connected": False},
    )
    assert off_resp.status_code == 200
    assert off_resp.json()["internet_connected"] is False

    # Buffer an anomalous reading with stable UUID
    buf_payload = {
        "gateway_id": gw_id,
        "equipment_id": equipment_id,
        "client_record_uuid": "edge-uuid-001",
        "timestamp": "2026-12-18T10:30:00Z",
        "sensor_name": "fan_vibration",
        "sensor_type": "vibration",
        "unit": "mm/s",
        "numeric_value": 9.4,
    }
    b1 = client.post("/api/v1/edge/buffer", headers=tech_headers, json=buf_payload)
    assert b1.status_code == 201, b1.text
    assert b1.json()["local_anomaly_flag"] is True

    # Sync while offline must refuse safely with 409
    fail_sync = client.post(f"/api/v1/edge/gateways/{gw_id}/sync", headers=tech_headers)
    assert fail_sync.status_code == 409

    # Restore connectivity and sync
    on_resp = client.put(
        f"/api/v1/edge/gateways/{gw_id}/connectivity",
        headers=tech_headers,
        json={"connectivity_status": "online", "internet_connected": True},
    )
    assert on_resp.status_code == 200

    ok_sync = client.post(f"/api/v1/edge/gateways/{gw_id}/sync", headers=tech_headers)
    assert ok_sync.status_code == 200, ok_sync.text
    assert ok_sync.json()["records_synced"] >= 1
    assert ok_sync.json()["status"] == "success"

    # Re-buffering with same UUID returns idempotent record without duplicates
    b_dup = client.post("/api/v1/edge/buffer", headers=tech_headers, json=buf_payload)
    assert b_dup.status_code == 201
    assert b_dup.json()["id"] == b1.json()["id"]
