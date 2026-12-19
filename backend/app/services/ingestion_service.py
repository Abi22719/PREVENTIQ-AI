import csv
import hashlib
import io
import json
import math
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.equipment import Equipment
from app.models.ingestion import SensorReading, SensorUpload
from app.schemas.ingestion import (
    DetectedColumnSchema,
    IngestionPreviewResponse,
    SensorReadingsPage,
    ValidationIssueItem,
)


TIMESTAMP_CANDIDATES = {
    "timestamp",
    "time",
    "datetime",
    "date_time",
    "date",
    "ts",
    "recorded_at",
    "logged_at",
    "utc_time",
    "sample_time",
}

SENSOR_KEYWORDS: list[tuple[str, tuple[str, ...], str]] = [
    ("vibration", ("vibr", "accel", "rms", "mms", "g_force"), "mm/s"),
    ("fan_speed", ("fan_speed", "speed", "rpm", "vfd", "hz", "freq"), "RPM"),
    ("valve_position", ("valve", "damper", "pos", "opening", "actuator"), "%"),
    ("energy_consumption", ("energy", "power", "kw", "kwh", "watt", "amp", "current"), "kW"),
    ("humidity", ("humid", "rh", "moisture", "dew"), "%RH"),
    ("pressure", ("press", "dp", "static", "pa", "kpa", "bar", "psi"), "Pa"),
    ("airflow", ("airflow", "flow", "cfm", "lps", "m3h", "velocity"), "CFM"),
    ("temperature", ("temp", "oat", "sat", "rat", "mat", "deg", "celsius", "fahrenheit"), "°C"),
]

# Short acronyms must match whole underscore/space-separated tokens, never substrings inside words like "vibRATion"
TOKEN_ONLY_KEYWORDS = {"oat", "sat", "rat", "mat", "rh", "dp", "pa", "hz", "kw", "deg", "pos"}

UNIT_PATTERNS: list[tuple[str, str]] = [
    (r"(?:^|[_\s\(\[])(deg_?c|celsius|c)(?:$|[_\s\)\]])", "°C"),
    (r"(?:^|[_\s\(\[])(deg_?f|fahrenheit|f)(?:$|[_\s\)\]])", "°F"),
    (r"(?:^|[_\s\(\[])(rh|pct_?rh|%rh)(?:$|[_\s\)\]])", "%RH"),
    (r"(?:^|[_\s\(\[])(pct|percent|%)(?:$|[_\s\)\]])", "%"),
    (r"(?:^|[_\s\(\[])(kpa)(?:$|[_\s\)\]])", "kPa"),
    (r"(?:^|[_\s\(\[])(pa)(?:$|[_\s\)\]])", "Pa"),
    (r"(?:^|[_\s\(\[])(psi)(?:$|[_\s\)\]])", "psi"),
    (r"(?:^|[_\s\(\[])(cfm)(?:$|[_\s\)\]])", "CFM"),
    (r"(?:^|[_\s\(\[])(lps|l/s)(?:$|[_\s\)\]])", "L/s"),
    (r"(?:^|[_\s\(\[])(m3h|m3/h)(?:$|[_\s\)\]])", "m³/h"),
    (r"(?:^|[_\s\(\[])(mms|mm/s|mm_s)(?:$|[_\s\)\]])", "mm/s"),
    (r"(?:^|[_\s\(\[])(rpm)(?:$|[_\s\)\]])", "RPM"),
    (r"(?:^|[_\s\(\[])(hz)(?:$|[_\s\)\]])", "Hz"),
    (r"(?:^|[_\s\(\[])(kwh)(?:$|[_\s\)\]])", "kWh"),
    (r"(?:^|[_\s\(\[])(kw)(?:$|[_\s\)\]])", "kW"),
]


def _parse_timestamp(raw: Any) -> Optional[datetime]:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text.lower() in {"null", "none", "nan", "na", "n/a", "-"}:
        return None
    # ISO 8601 fast path
    iso_candidate = text.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(iso_candidate)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        pass

    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%d-%m-%Y %H:%M:%S",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y %H:%M",
    ):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _parse_numeric(raw: Any) -> Optional[float]:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        return None if (math.isnan(val) or math.isinf(val)) else val
    text = str(raw).strip()
    if not text or text.lower() in {"null", "none", "nan", "na", "n/a", "err", "error", "-"}:
        return None
    try:
        val = float(text)
        return None if (math.isnan(val) or math.isinf(val)) else val
    except ValueError:
        return None


def detect_sensor_type_and_unit(col_name: str, sample_values: list[float]) -> tuple[str, str, float]:
    lowered = col_name.strip().lower()
    tokens = set(re.split(r"[^a-z0-9]+", lowered))
    detected_type = "other"
    default_unit = "unit"
    confidence = 0.55

    for stype, keywords, dunit in SENSOR_KEYWORDS:
        matched = False
        for kw in keywords:
            if kw in TOKEN_ONLY_KEYWORDS:
                if kw in tokens:
                    matched = True
                    break
            elif kw in lowered:
                matched = True
                break
        if matched:
            detected_type = stype
            default_unit = dunit
            confidence = 0.92
            break

    detected_unit = default_unit
    for pattern, unit_label in UNIT_PATTERNS:
        if re.search(pattern, lowered):
            detected_unit = unit_label
            confidence = min(0.99, confidence + 0.06)
            break

    # Range-based refinement for temperature (°C vs °F) if unit wasn't explicit
    if detected_type == "temperature" and detected_unit == "°C" and sample_values:
        avg = sum(sample_values) / len(sample_values)
        if avg > 50 and "c" not in lowered:
            detected_unit = "°F"

    return detected_type, detected_unit, round(confidence, 2)


def _detect_timestamp_column(headers: list[str], rows: list[dict[str, Any]]) -> Optional[str]:
    for h in headers:
        norm = re.sub(r"[^a-z0-9_]", "", h.strip().lower())
        if norm in TIMESTAMP_CANDIDATES or "time" in norm or "date" in norm:
            # Verify at least 1 row parses as a timestamp (or header explicitly says timestamp)
            if any(_parse_timestamp(r.get(h)) is not None for r in rows[:20]):
                return h
    # Fallback: check if any column parses cleanly as datetime
    for h in headers:
        parsed_count = sum(1 for r in rows[:15] if _parse_timestamp(r.get(h)) is not None)
        if parsed_count >= max(1, min(len(rows), 15) // 2):
            return h
    return None


def _parse_raw_file(file_bytes: bytes, file_format: str) -> tuple[list[str], list[dict[str, Any]]]:
    try:
        text = file_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be UTF-8 encoded text (CSV or JSON).",
        ) from exc

    if not text.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if file_format == "csv":
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="CSV file has no header row.",
            )
        headers = [h.strip() for h in reader.fieldnames if h and h.strip()]
        if not headers:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="CSV header columns are blank or malformed.",
            )
        rows: list[dict[str, Any]] = []
        for raw_row in reader:
            cleaned_row = {(k.strip() if k else ""): v for k, v in raw_row.items() if k and k.strip()}
            rows.append(cleaned_row)
        return headers, rows

    if file_format == "json":
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid JSON syntax: {exc.msg} at line {exc.lineno}.",
            ) from exc

        if isinstance(parsed, dict):
            for key in ("records", "data", "readings", "rows"):
                if isinstance(parsed.get(key), list):
                    parsed = parsed[key]
                    break
        if not isinstance(parsed, list) or not parsed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="JSON dataset must be a non-empty array of sensor objects (or contain 'records'/'data').",
            )
        if not all(isinstance(item, dict) for item in parsed):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Each JSON record must be a key-value object.",
            )
        headers = []
        seen = set()
        for item in parsed:
            for k in item.keys():
                ks = str(k).strip()
                if ks and ks not in seen:
                    seen.add(ks)
                    headers.append(ks)
        return headers, parsed

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Unsupported file format. Only CSV and JSON files are supported.",
    )


def _analyze_dataset(
    headers: list[str],
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dataset contains headers but zero data rows.",
        )

    ts_col = _detect_timestamp_column(headers, rows)
    errors: list[str] = []
    warnings: list[str] = []
    issue_samples: list[ValidationIssueItem] = []

    if not ts_col:
        errors.append(
            "No valid timestamp column could be detected. Include a column such as 'timestamp', 'time', or 'recorded_at' with ISO-8601 or standard date-time values."
        )

    candidate_cols = [h for h in headers if h != ts_col]
    if not candidate_cols:
        errors.append("No sensor reading columns found besides the timestamp column.")

    detected_columns: list[DetectedColumnSchema] = []
    if ts_col:
        ts_samples = [rows[i].get(ts_col) for i in range(min(5, len(rows)))]
        valid_ts = sum(1 for r in rows if _parse_timestamp(r.get(ts_col)) is not None)
        detected_columns.append(
            DetectedColumnSchema(
                column_name=ts_col,
                role="timestamp",
                confidence=0.98,
                sample_values=ts_samples,
                valid_count=valid_ts,
                invalid_count=len(rows) - valid_ts,
            )
        )

    sensor_cols: list[str] = []
    sensor_meta: dict[str, dict[str, Any]] = {}
    for col in candidate_cols:
        raw_vals = [r.get(col) for r in rows]
        numeric_samples = [v for v in (_parse_numeric(rv) for rv in raw_vals[:50]) if v is not None]
        non_empty_count = sum(1 for rv in raw_vals if rv is not None and str(rv).strip() != "")
        valid_num_count = sum(1 for rv in raw_vals if _parse_numeric(rv) is not None)

        # Treat column as sensor if any numeric values exist or name matches HVAC keywords
        stype, unit, conf = detect_sensor_type_and_unit(col, numeric_samples)
        is_sensor = valid_num_count > 0 or stype != "other"
        if is_sensor:
            sensor_cols.append(col)
            sensor_meta[col] = {
                "sensor_type": stype,
                "unit": unit,
                "confidence": conf,
            }
            detected_columns.append(
                DetectedColumnSchema(
                    column_name=col,
                    role="sensor",
                    sensor_type=stype,
                    detected_unit=unit,
                    confidence=conf,
                    sample_values=raw_vals[:5],
                    valid_count=valid_num_count,
                    invalid_count=len(rows) - valid_num_count,
                )
            )
        else:
            detected_columns.append(
                DetectedColumnSchema(
                    column_name=col,
                    role="metadata",
                    confidence=0.7,
                    sample_values=raw_vals[:5],
                    valid_count=non_empty_count,
                    invalid_count=len(rows) - non_empty_count,
                )
            )

    if not sensor_cols:
        errors.append("No numeric HVAC sensor columns detected in the uploaded dataset.")

    # Row-level inspection & duplicate/missing timestamp/invalid value tracking
    parsed_readings: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()
    missing_timestamps_count = 0
    valid_count = 0
    invalid_count = 0
    duplicate_count = 0

    for idx, row in enumerate(rows, start=1):
        raw_ts = row.get(ts_col) if ts_col else None
        parsed_ts = _parse_timestamp(raw_ts) if ts_col else None
        if parsed_ts is None:
            missing_timestamps_count += 1
            if len(issue_samples) < 50:
                issue_samples.append(
                    ValidationIssueItem(
                        row_index=idx,
                        column=ts_col,
                        issue_type="missing_or_invalid_timestamp",
                        message=f"Row {idx}: missing or unparseable timestamp '{raw_ts}'",
                        raw_value=None if raw_ts is None else str(raw_ts),
                    )
                )

        for col in sensor_cols:
            raw_val = row.get(col)
            raw_val_str = None if raw_val is None else str(raw_val)
            num_val = _parse_numeric(raw_val)
            meta = sensor_meta[col]

            is_dup = False
            issues: list[str] = []

            if parsed_ts is None:
                issues.append("missing_or_invalid_timestamp")
            else:
                key = (parsed_ts.isoformat(), col)
                if key in seen_keys:
                    is_dup = True
                    duplicate_count += 1
                    issues.append("duplicate_record")
                    if len(issue_samples) < 50:
                        issue_samples.append(
                            ValidationIssueItem(
                                row_index=idx,
                                column=col,
                                issue_type="duplicate_record",
                                message=f"Row {idx} ({col}): duplicate timestamp {parsed_ts.isoformat()}",
                                raw_value=raw_val_str,
                            )
                        )
                else:
                    seen_keys.add(key)

            if num_val is None:
                issues.append("missing_or_non_numeric_value")
                if len(issue_samples) < 50:
                    issue_samples.append(
                        ValidationIssueItem(
                            row_index=idx,
                            column=col,
                            issue_type="missing_or_non_numeric_value",
                            message=f"Row {idx} ({col}): invalid or missing numeric reading '{raw_val_str}'",
                            raw_value=raw_val_str,
                        )
                    )

            is_valid = len(issues) == 0
            if is_valid:
                valid_count += 1
            else:
                invalid_count += 1

            parsed_readings.append(
                {
                    "row_index": idx,
                    "timestamp": parsed_ts,
                    "raw_timestamp": None if raw_ts is None else str(raw_ts)[:120],
                    "sensor_name": col,
                    "sensor_type": meta["sensor_type"],
                    "unit": meta["unit"],
                    "raw_value": None if raw_val_str is None else raw_val_str[:120],
                    "numeric_value": num_val,
                    "is_valid": is_valid,
                    "is_duplicate": is_dup,
                    "validation_issue": "; ".join(issues) if issues else None,
                }
            )

    if missing_timestamps_count > 0:
        warnings.append(
            f"{missing_timestamps_count} row(s) have missing or invalid timestamps and will be preserved with validation flags."
        )
    if duplicate_count > 0:
        warnings.append(
            f"{duplicate_count} duplicate sensor reading(s) detected and flagged (never silently discarded)."
        )
    non_dup_invalid = invalid_count - duplicate_count
    if non_dup_invalid > 0:
        warnings.append(
            f"{non_dup_invalid} reading(s) have missing or non-numeric values and will be flagged in the processed records."
        )

    return {
        "detected_timestamp_column": ts_col,
        "detected_columns": detected_columns,
        "sensor_cols": sensor_cols,
        "sensor_meta": sensor_meta,
        "row_count_raw": len(rows),
        "reading_count_total": len(parsed_readings),
        "reading_count_valid": valid_count,
        "reading_count_invalid": invalid_count,
        "reading_count_duplicates": duplicate_count,
        "missing_timestamps_count": missing_timestamps_count,
        "errors": errors,
        "warnings": warnings,
        "issue_samples": issue_samples,
        "sample_rows": rows[:20],
        "parsed_readings": parsed_readings,
        "can_import": len(errors) == 0 and valid_count > 0,
    }


def _store_raw_file(file_bytes: bytes, original_filename: str) -> tuple[str, str]:
    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", Path(original_filename).name)
    stored_name = f"{uuid.uuid4().hex}_{safe_name}"
    dest = upload_dir / stored_name
    dest.write_bytes(file_bytes)
    sha256 = hashlib.sha256(file_bytes).hexdigest()
    return str(dest), sha256


def _validate_upload_request(db: Session, equipment_id: int, filename: str, file_bytes: bytes) -> tuple[Equipment, str]:
    eq = db.get(Equipment, equipment_id)
    if not eq:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Equipment with id {equipment_id} not found.",
        )
    if eq.is_archived:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot upload sensor data to archived equipment. Restore the asset first.",
        )

    ext = Path(filename or "").suffix.lower().lstrip(".")
    if ext not in {"csv", "json"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file type. Only .csv and .json sensor datasets are accepted.",
        )

    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(file_bytes) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(file_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )
    return eq, ext


async def preview_upload(
    db: Session,
    equipment_id: int,
    file: UploadFile,
    user_id: int,
) -> IngestionPreviewResponse:
    file_bytes = await file.read()
    filename = file.filename or "dataset.csv"
    eq, ext = _validate_upload_request(db, equipment_id, filename, file_bytes)
    headers, rows = _parse_raw_file(file_bytes, ext)
    analysis = _analyze_dataset(headers, rows)

    stored_path, sha256 = _store_raw_file(file_bytes, filename)
    schema_dict = {col.column_name: col.model_dump() for col in analysis["detected_columns"]}
    validation_report = {
        "errors": analysis["errors"],
        "warnings": analysis["warnings"],
        "issue_samples": [item.model_dump() for item in analysis["issue_samples"]],
    }

    upload_record = SensorUpload(
        equipment_id=eq.id,
        uploaded_by=user_id,
        original_filename=filename,
        stored_filepath=stored_path,
        file_format=ext,
        file_size_bytes=len(file_bytes),
        file_hash_sha256=sha256,
        status="previewed" if analysis["can_import"] else "failed",
        row_count_raw=analysis["row_count_raw"],
        row_count_valid=analysis["reading_count_valid"],
        row_count_invalid=analysis["reading_count_invalid"],
        row_count_duplicates=analysis["reading_count_duplicates"],
        missing_timestamps_count=analysis["missing_timestamps_count"],
        detected_timestamp_column=analysis["detected_timestamp_column"],
        detected_schema=schema_dict,
        validation_report=validation_report,
    )
    db.add(upload_record)
    db.commit()
    db.refresh(upload_record)

    return IngestionPreviewResponse(
        preview_upload_id=upload_record.id,
        equipment_id=eq.id,
        equipment_name=eq.name,
        original_filename=filename,
        file_format=ext,
        file_size_bytes=len(file_bytes),
        detected_timestamp_column=analysis["detected_timestamp_column"],
        detected_columns=analysis["detected_columns"],
        row_count_raw=analysis["row_count_raw"],
        reading_count_total=analysis["reading_count_total"],
        reading_count_valid=analysis["reading_count_valid"],
        reading_count_invalid=analysis["reading_count_invalid"],
        reading_count_duplicates=analysis["reading_count_duplicates"],
        missing_timestamps_count=analysis["missing_timestamps_count"],
        errors=analysis["errors"],
        warnings=analysis["warnings"],
        issue_samples=analysis["issue_samples"],
        sample_rows=analysis["sample_rows"],
        can_import=analysis["can_import"],
    )


def _persist_readings_for_upload(db: Session, upload: SensorUpload, analysis: dict[str, Any]) -> SensorUpload:
    if not analysis["can_import"]:
        upload.status = "failed"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="; ".join(analysis["errors"]) or "Dataset cannot be imported because it contains no valid readings.",
        )

    # Clear any existing readings if re-importing the same upload ID
    db.query(SensorReading).filter(SensorReading.upload_id == upload.id).delete()

    reading_objects = [
        SensorReading(
            upload_id=upload.id,
            equipment_id=upload.equipment_id,
            row_index=item["row_index"],
            timestamp=item["timestamp"],
            raw_timestamp=item["raw_timestamp"],
            sensor_name=item["sensor_name"],
            sensor_type=item["sensor_type"],
            unit=item["unit"],
            raw_value=item["raw_value"],
            numeric_value=item["numeric_value"],
            is_valid=item["is_valid"],
            is_duplicate=item["is_duplicate"],
            validation_issue=item["validation_issue"],
        )
        for item in analysis["parsed_readings"]
    ]
    db.bulk_save_objects(reading_objects)

    has_issues = (
        analysis["reading_count_invalid"] > 0
        or analysis["reading_count_duplicates"] > 0
        or analysis["missing_timestamps_count"] > 0
    )
    upload.status = "imported_with_warnings" if has_issues else "imported"
    upload.imported_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(upload)
    return upload


def confirm_import_from_preview(db: Session, upload_id: int) -> SensorUpload:
    upload = db.get(SensorUpload, upload_id)
    if not upload:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preview upload record not found.")
    if upload.status in {"imported", "imported_with_warnings"}:
        return upload

    raw_path = Path(upload.stored_filepath)
    if not raw_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Original uploaded raw file is missing from storage.",
        )

    file_bytes = raw_path.read_bytes()
    headers, rows = _parse_raw_file(file_bytes, upload.file_format)
    analysis = _analyze_dataset(headers, rows)
    return _persist_readings_for_upload(db, upload, analysis)


async def direct_import_upload(
    db: Session,
    equipment_id: int,
    file: UploadFile,
    user_id: int,
) -> SensorUpload:
    preview_res = await preview_upload(db, equipment_id, file, user_id)
    return confirm_import_from_preview(db, preview_res.preview_upload_id)


def list_uploads(
    db: Session,
    equipment_id: Optional[int] = None,
    status_filter: Optional[str] = None,
) -> list[SensorUpload]:
    stmt = select(SensorUpload).order_by(SensorUpload.created_at.desc())
    if equipment_id is not None:
        stmt = stmt.where(SensorUpload.equipment_id == equipment_id)
    if status_filter:
        stmt = stmt.where(SensorUpload.status == status_filter)
    return list(db.scalars(stmt).all())


def get_upload_readings(
    db: Session,
    upload_id: int,
    valid_only: Optional[bool] = None,
    sensor_name: Optional[str] = None,
    page: int = 1,
    page_size: int = 50,
) -> SensorReadingsPage:
    upload = db.get(SensorUpload, upload_id)
    if not upload:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sensor upload not found.")

    stmt = select(SensorReading).where(SensorReading.upload_id == upload_id)
    if valid_only is True:
        stmt = stmt.where(SensorReading.is_valid.is_(True))
    elif valid_only is False:
        stmt = stmt.where(SensorReading.is_valid.is_(False))
    if sensor_name:
        stmt = stmt.where(SensorReading.sensor_name == sensor_name)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    offset = (page - 1) * page_size
    items = list(
        db.scalars(stmt.order_by(SensorReading.row_index.asc(), SensorReading.id.asc()).offset(offset).limit(page_size)).all()
    )
    return SensorReadingsPage(items=items, total=total, page=page, page_size=page_size)
