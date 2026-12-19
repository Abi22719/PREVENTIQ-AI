import io
import json
from pathlib import Path


def _create_equipment(client, fm_headers, asset_id="AHU-ING-01") -> int:
    res = client.post(
        "/api/v1/equipment",
        headers=fm_headers,
        json={
            "asset_id": asset_id,
            "name": "Ingestion Test AHU",
            "category": "AHU",
            "manufacturer": "Trane",
            "model": "CSAA",
            "location": "Plant 1",
            "installation_date": "2024-01-01",
        },
    )
    assert res.status_code == 201
    return res.json()["id"]


def test_csv_preview_import_and_preserve_invalid_records(client, fm_headers, tech_headers):
    eq_id = _create_equipment(client, fm_headers, "AHU-ING-01")

    csv_content = (
        "timestamp,supply_air_temp_c,airflow_cfm,fan_vibration_mms\n"
        "2026-12-18T08:00:00Z,13.5,18500,1.40\n"
        "2026-12-18T08:05:00Z,13.6,18550,1.42\n"
        "2026-12-18T08:05:00Z,13.6,18550,1.42\n"
        ",14.0,18600,1.45\n"
        "2026-12-18T08:15:00Z,BAD_NUM,18700,1.50\n"
    )
    files = {"file": ("ahu_data.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")}
    preview_res = client.post(
        "/api/v1/ingestion/preview",
        headers=tech_headers,
        data={"equipment_id": str(eq_id)},
        files=files,
    )
    assert preview_res.status_code == 200, preview_res.text
    preview = preview_res.json()
    assert preview["detected_timestamp_column"] == "timestamp"
    assert preview["reading_count_duplicates"] == 3
    assert preview["missing_timestamps_count"] == 1
    assert preview["reading_count_invalid"] > 0
    assert preview["can_import"] is True

    col_map = {c["column_name"]: c for c in preview["detected_columns"]}
    assert col_map["supply_air_temp_c"]["sensor_type"] == "temperature"
    assert col_map["supply_air_temp_c"]["detected_unit"] == "°C"
    assert col_map["airflow_cfm"]["sensor_type"] == "airflow"
    assert col_map["fan_vibration_mms"]["sensor_type"] == "vibration"

    # Confirm import
    imp_res = client.post(
        f"/api/v1/ingestion/import/{preview['preview_upload_id']}",
        headers=tech_headers,
    )
    assert imp_res.status_code == 200, imp_res.text
    upload_data = imp_res.json()
    assert upload_data["status"] == "imported_with_warnings"
    assert Path(upload_data["stored_filepath"]).exists()

    # Invalid & duplicate rows are preserved (never silently discarded)
    invalid_records = client.get(
        f"/api/v1/ingestion/uploads/{upload_data['id']}/records?valid_only=false",
        headers=tech_headers,
    )
    assert invalid_records.status_code == 200
    assert invalid_records.json()["total"] == upload_data["row_count_invalid"]


def test_json_upload_and_invalid_file_errors(client, fm_headers):
    eq_id = _create_equipment(client, fm_headers, "AHU-ING-02")

    # Reject unsupported file extension clearly
    bad_ext = client.post(
        "/api/v1/ingestion/preview",
        headers=fm_headers,
        data={"equipment_id": str(eq_id)},
        files={"file": ("notes.txt", io.BytesIO(b"hello"), "text/plain")},
    )
    assert bad_ext.status_code == 400
    assert "Only .csv and .json" in bad_ext.json()["detail"]

    # Valid JSON upload
    payload = [
        {"timestamp": "2026-12-18T09:00:00Z", "return_humidity_rh": 48.2, "ahu_power_kw": 15.1},
        {"timestamp": "2026-12-18T09:05:00Z", "return_humidity_rh": 48.7, "ahu_power_kw": 15.3},
    ]
    json_bytes = json.dumps(payload).encode("utf-8")
    up_res = client.post(
        "/api/v1/ingestion/upload",
        headers=fm_headers,
        data={"equipment_id": str(eq_id)},
        files={"file": ("telemetry.json", io.BytesIO(json_bytes), "application/json")},
    )
    assert up_res.status_code == 201, up_res.text
    assert up_res.json()["status"] == "imported"
    assert up_res.json()["row_count_valid"] == 4
