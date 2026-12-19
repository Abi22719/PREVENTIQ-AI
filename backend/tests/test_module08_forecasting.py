import io


def test_forecasting_uncertainty_insufficient_history_and_conditional_rul(
    client, fm_headers, tech_headers
):
    eq_res = client.post(
        "/api/v1/equipment",
        headers=fm_headers,
        json={
            "asset_id": "AHU-FC-01",
            "name": "Forecasting Test AHU",
            "category": "AHU",
            "manufacturer": "Daikin",
            "model": "D-40",
            "location": "Plant 2",
            "installation_date": "2024-05-01",
        },
    )
    assert eq_res.status_code == 201
    eq_id = eq_res.json()["id"]

    # 1. Short history (< 8 points) -> insufficient_history=True & RUL refused
    short_csv = (
        "timestamp,supply_air_temp_c\n"
        "2026-12-18T08:00:00Z,13.5\n"
        "2026-12-18T08:15:00Z,13.8\n"
        "2026-12-18T08:30:00Z,14.1\n"
        "2026-12-18T08:45:00Z,14.4\n"
    )
    up_short = client.post(
        "/api/v1/ingestion/upload",
        headers=tech_headers,
        data={"equipment_id": str(eq_id)},
        files={"file": ("short.csv", io.BytesIO(short_csv.encode("utf-8")), "text/csv")},
    )
    assert up_short.status_code == 201

    fc_short = client.post(
        "/api/v1/forecasting/run",
        headers=tech_headers,
        json={
            "equipment_id": eq_id,
            "upload_id": up_short.json()["id"],
            "target_sensor": "supply_air_temp_c",
            "horizon_steps": 6,
            "step_minutes": 15,
        },
    )
    assert fc_short.status_code == 201, fc_short.text
    short_out = fc_short.json()
    assert short_out["insufficient_history"] is True
    assert short_out["rul_supported"] is False
    assert short_out["rul_estimate_hours"] is None
    assert len(short_out["forecast_points"]) == 6

    # 2. Longer 18-point steady upward degradation dataset -> supports conditional RUL window + backtest
    rows = ["timestamp,fan_vibration_mms"]
    for i in range(18):
        hr = 8 + (i * 15) // 60
        mn = (i * 15) % 60
        val = round(1.5 + i * 0.25, 2)
        rows.append(f"2026-12-18T{hr:02d}:{mn:02d}:00Z,{val}")
    long_csv = "\n".join(rows) + "\n"

    up_long = client.post(
        "/api/v1/ingestion/upload",
        headers=tech_headers,
        data={"equipment_id": str(eq_id)},
        files={"file": ("long.csv", io.BytesIO(long_csv.encode("utf-8")), "text/csv")},
    )
    assert up_long.status_code == 201
    long_id = up_long.json()["id"]

    # Run Module 04 quality first so quality score feeds into forecast
    client.post(f"/api/v1/quality/analyze/{long_id}", headers=tech_headers)

    fc_long = client.post(
        "/api/v1/forecasting/run",
        headers=tech_headers,
        json={
            "equipment_id": eq_id,
            "upload_id": long_id,
            "target_sensor": "fan_vibration_mms",
            "horizon_steps": 8,
            "step_minutes": 15,
            "critical_upper_threshold": 12.0,
        },
    )
    assert fc_long.status_code == 201, fc_long.text
    long_out = fc_long.json()
    assert long_out["insufficient_history"] is False
    assert long_out["risk_trend"] == "increasing_risk"
    assert long_out["rul_supported"] is True
    assert long_out["rul_confidence_interval"] is not None
    assert long_out["evaluation_metrics"]["evaluated"] is True
