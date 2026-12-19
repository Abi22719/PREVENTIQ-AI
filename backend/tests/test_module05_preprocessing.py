import io
from sqlalchemy import select
from app.models.ingestion import SensorReading


def test_preprocessing_pipeline_train_inference_reuse_and_no_leakage(
    client, db_session, fm_headers, tech_headers
):
    eq_res = client.post(
        "/api/v1/equipment",
        headers=fm_headers,
        json={
            "asset_id": "AHU-PREP-01",
            "name": "Preprocessing Test AHU",
            "category": "AHU",
            "manufacturer": "Trane",
            "model": "CSAA-25",
            "location": "Building West",
            "installation_date": "2024-04-01",
        },
    )
    assert eq_res.status_code == 201
    eq_id = eq_res.json()["id"]

    # Upload clean training dataset
    train_csv = (
        "timestamp,supply_air_temp_c,airflow_cfm,ahu_power_kw\n"
        "2026-12-18T08:00:00Z,13.0,18000,14.5\n"
        "2026-12-18T08:05:00Z,13.2,18200,14.8\n"
        "2026-12-18T08:10:00Z,13.4,18400,15.0\n"
        "2026-12-18T08:15:00Z,13.6,18600,15.3\n"
        "2026-12-18T08:20:00Z,13.8,18800,15.6\n"
        "2026-12-18T08:25:00Z,14.0,19000,15.9\n"
    )
    up_train = client.post(
        "/api/v1/ingestion/upload",
        headers=tech_headers,
        data={"equipment_id": str(eq_id)},
        files={"file": ("train.csv", io.BytesIO(train_csv.encode("utf-8")), "text/csv")},
    )
    assert up_train.status_code == 201
    train_upload_id = up_train.json()["id"]

    # Run quality analysis (Module 04) first
    q_res = client.post(f"/api/v1/quality/analyze/{train_upload_id}", headers=tech_headers)
    assert q_res.status_code == 201

    # Create reusable pipeline (Module 05)
    pipe_res = client.post(
        "/api/v1/preprocessing/pipelines",
        headers=fm_headers,
        json={
            "name": "AHU-Test-Pipeline",
            "equipment_id": eq_id,
            "description": "5-min resampled standard scaled features",
            "config": {
                "use_cleaned_data": True,
                "min_quality_score": 50.0,
                "missing_value_strategy": "ffill",
                "resample_rule": "5min",
                "aggregation_method": "mean",
                "rolling_windows": [2, 3],
                "include_rate_of_change": True,
                "include_time_features": True,
                "scaling_method": "standard",
            },
        },
    )
    assert pipe_res.status_code == 201, pipe_res.text
    pipeline_id = pipe_res.json()["id"]

    # Snapshot raw readings to confirm zero mutation
    raw_before = db_session.scalars(
        select(SensorReading.numeric_value).where(SensorReading.upload_id == train_upload_id)
    ).all()

    # Execute in 'train' mode
    run_train = client.post(
        "/api/v1/preprocessing/run",
        headers=tech_headers,
        json={
            "pipeline_id": pipeline_id,
            "upload_id": train_upload_id,
            "mode": "train",
        },
    )
    assert run_train.status_code == 201, run_train.text
    train_out = run_train.json()
    assert train_out["leakage_check_passed"] is True
    assert train_out["feature_count"] > 15
    assert train_out["output_rows"] == 6

    # Upload a new inference dataset and reuse the exact fitted pipeline in 'inference' mode
    inf_csv = (
        "timestamp,supply_air_temp_c,airflow_cfm,ahu_power_kw\n"
        "2026-12-19T08:00:00Z,15.0,19500,16.5\n"
        "2026-12-19T08:05:00Z,15.5,19800,16.9\n"
        "2026-12-19T08:10:00Z,16.0,20000,17.2\n"
    )
    up_inf = client.post(
        "/api/v1/ingestion/upload",
        headers=tech_headers,
        data={"equipment_id": str(eq_id)},
        files={"file": ("infer.csv", io.BytesIO(inf_csv.encode("utf-8")), "text/csv")},
    )
    assert up_inf.status_code == 201
    inf_upload_id = up_inf.json()["id"]

    run_inf = client.post(
        "/api/v1/preprocessing/run",
        headers=tech_headers,
        json={
            "pipeline_id": pipeline_id,
            "upload_id": inf_upload_id,
            "mode": "inference",
        },
    )
    assert run_inf.status_code == 201, run_inf.text
    inf_out = run_inf.json()
    assert inf_out["feature_count"] == train_out["feature_count"]
    assert inf_out["leakage_check_details"]["scaler_fit_policy"] == "reused_saved_train_scaler_no_refit"

    # Preview engineered output
    prev_res = client.get(f"/api/v1/preprocessing/runs/{inf_out['id']}/preview", headers=tech_headers)
    assert prev_res.status_code == 200
    assert prev_res.json()["total_rows"] == 3

    # Equipment feature summary updated
    sum_res = client.get(f"/api/v1/preprocessing/equipment/{eq_id}/summary", headers=tech_headers)
    assert sum_res.status_code == 200
    assert sum_res.json()["feature_count"] == train_out["feature_count"]

    # Confirm original readings remained completely untouched
    raw_after = db_session.scalars(
        select(SensorReading.numeric_value).where(SensorReading.upload_id == train_upload_id)
    ).all()
    assert raw_before == raw_after
