import io


def test_fault_detection_baseline_models_missing_features_and_custom_training(client, fm_headers, tech_headers):
    # Verify baseline Isolation Forest, XGBoost, and RandomForest models register with measured metrics
    models_res = client.get("/api/v1/fault-detection/models", headers=tech_headers)
    assert models_res.status_code == 200, models_res.text
    models = models_res.json()
    assert len(models) >= 3
    for m in models:
        assert m["evaluation_metrics"]["evaluated_on_labeled_data"] is True
        assert m["evaluation_metrics"]["f1_weighted"] is not None

    eq_res = client.post(
        "/api/v1/equipment",
        headers=fm_headers,
        json={
            "asset_id": "AHU-FD-01",
            "name": "Fault Detection AHU",
            "category": "AHU",
            "manufacturer": "Trane",
            "model": "CSAA-30",
            "location": "Roof 1",
            "installation_date": "2024-01-10",
        },
    )
    assert eq_res.status_code == 201
    eq_id = eq_res.json()["id"]

    # Upload dataset with ONLY a subset of sensors (tests missing-feature imputation)
    # and an abnormal filter-restriction reading at the end
    csv_data = (
        "timestamp,supply_air_temp_c,static_pressure_pa,airflow_cfm,ahu_power_kw\n"
        "2026-12-18T08:00:00Z,13.5,314.0,18600,15.2\n"
        "2026-12-18T08:05:00Z,13.6,315.0,18650,15.3\n"
        "2026-12-18T08:10:00Z,13.7,316.0,18700,15.4\n"
        "2026-12-18T08:15:00Z,13.5,425.0,14500,18.9\n"
    )
    up_res = client.post(
        "/api/v1/ingestion/upload",
        headers=tech_headers,
        data={"equipment_id": str(eq_id)},
        files={"file": ("fd_test.csv", io.BytesIO(csv_data.encode("utf-8")), "text/csv")},
    )
    assert up_res.status_code == 201
    upload_id = up_res.json()["id"]

    # Recommendation by equipment & available sensors
    rec_res = client.get(
        f"/api/v1/fault-detection/recommend/{eq_id}?upload_id={upload_id}",
        headers=tech_headers,
    )
    assert rec_res.status_code == 200
    assert rec_res.json()["recommended_anomaly_model"] is not None

    # Execute multi-model detection
    det_res = client.post(
        "/api/v1/fault-detection/run",
        headers=tech_headers,
        json={"upload_id": upload_id, "use_cleaned_data": True},
    )
    assert det_res.status_code == 201, det_res.text
    det = det_res.json()
    assert det["total_samples"] == 4
    assert det["anomaly_count"] >= 1
    assert len(det["summary"]["missing_features_imputed"]) > 0
    # Verify anomaly vs confirmed diagnosis distinction
    assert any("NOT a confirmed" in a["distinction_note"] for a in det["anomalies"])

    # Train custom unlabeled Isolation Forest (must NOT claim accuracy)
    cust_iso = client.post(
        "/api/v1/fault-detection/models/train-isolation-forest",
        headers=fm_headers,
        json={
            "name": "Custom-AHU-IForest",
            "upload_id": upload_id,
            "equipment_category": "AHU",
            "contamination": 0.1,
        },
    )
    # 4 samples < 10 minimum -> clearly rejected
    assert cust_iso.status_code == 400
