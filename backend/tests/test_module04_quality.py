import io
from sqlalchemy import select
from app.models.ingestion import SensorReading


def test_quality_engine_detects_anomalies_preserves_raw_and_serves_predictive_context(
    client, db_session, fm_headers, tech_headers
):
    eq_res = client.post(
        "/api/v1/equipment",
        headers=fm_headers,
        json={
            "asset_id": "AHU-QUAL-01",
            "name": "Quality Engine Test AHU",
            "category": "AHU",
            "manufacturer": "Daikin",
            "model": "DM-20",
            "location": "North Tower",
            "installation_date": "2024-02-01",
        },
    )
    assert eq_res.status_code == 201
    eq_id = eq_res.json()["id"]

    # Dataset containing: outlier (92.0 > max_valid 75), stuck sensor (static_pressure_pa=315.0 x 8),
    # missing value (NA), and 35-min gap
    csv_data = (
        "timestamp,supply_air_temp_c,static_pressure_pa\n"
        "2026-12-18T10:00:00Z,13.5,314.0\n"
        "2026-12-18T10:05:00Z,13.6,315.0\n"
        "2026-12-18T10:10:00Z,13.7,315.0\n"
        "2026-12-18T10:15:00Z,92.0,315.0\n"
        "2026-12-18T10:20:00Z,13.8,315.0\n"
        "2026-12-18T10:25:00Z,13.9,315.0\n"
        "2026-12-18T10:30:00Z,14.1,315.0\n"
        "2026-12-18T11:05:00Z,NA,315.0\n"
        "2026-12-18T11:10:00Z,14.4,315.0\n"
        "2026-12-18T11:15:00Z,14.5,316.5\n"
    )
    up_res = client.post(
        "/api/v1/ingestion/upload",
        headers=tech_headers,
        data={"equipment_id": str(eq_id)},
        files={"file": ("quality_sample.csv", io.BytesIO(csv_data.encode("utf-8")), "text/csv")},
    )
    assert up_res.status_code == 201
    upload_id = up_res.json()["id"]

    # Snapshot original raw values count before quality analysis
    raw_before = db_session.scalars(
        select(SensorReading.numeric_value).where(SensorReading.upload_id == upload_id)
    ).all()

    # Run quality analysis
    q_res = client.post(f"/api/v1/quality/analyze/{upload_id}", headers=tech_headers)
    assert q_res.status_code == 201, q_res.text
    report = q_res.json()

    assert 0 <= report["overall_score"] <= 100
    assert report["total_warnings"] >= 3
    warning_types = {w["warning_type"] for w in report["warnings"]}
    assert "stuck_sensor" in warning_types
    assert "irregular_timestamp" in warning_types
    assert "missing_readings" in warning_types
    assert "suspicious_range" in warning_types

    # Verify original readings were NOT altered
    raw_after = db_session.scalars(
        select(SensorReading.numeric_value).where(SensorReading.upload_id == upload_id)
    ).all()
    assert raw_before == raw_after

    # Verify cleaned readings are stored separately
    cleaned_res = client.get(f"/api/v1/quality/reports/{report['id']}/cleaned", headers=tech_headers)
    assert cleaned_res.status_code == 200
    assert len(cleaned_res.json()) > 0

    # Verify predictive engine quality context endpoint
    pred_ctx = client.get(f"/api/v1/quality/predictive-context/{eq_id}", headers=tech_headers)
    assert pred_ctx.status_code == 200
    ctx = pred_ctx.json()
    assert ctx["has_quality_report"] is True
    assert ctx["overall_score"] == report["overall_score"]
    assert len(ctx["warnings"]) == report["total_warnings"]

    # Verify threshold configuration (FM allowed, Tech forbidden)
    tech_thresh = client.put(
        "/api/v1/quality/thresholds",
        headers=tech_headers,
        json={
            "sensor_type": "temperature",
            "expected_unit": "°C",
            "min_valid": -20.0,
            "max_valid": 60.0,
        },
    )
    assert tech_thresh.status_code == 403

    fm_thresh = client.put(
        "/api/v1/quality/thresholds",
        headers=fm_headers,
        json={
            "equipment_id": eq_id,
            "sensor_type": "temperature",
            "expected_unit": "°C",
            "min_valid": -20.0,
            "max_valid": 60.0,
        },
    )
    assert fm_thresh.status_code == 200
