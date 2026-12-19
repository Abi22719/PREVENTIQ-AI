# PREVENTIQ AI — Technical Documentation (Modules 01–05)

## Module 01: User Authentication & Role Management
- **Password Security:** Passwords are validated for complexity (8–128 chars, upper, lower, digit) and hashed with `bcrypt` using SHA-256 + base64 pre-hashing to preserve full entropy for arbitrary-length passphrases.
- **JWT & Stateful Logout:** `PyJWT` signs short-lived access tokens and refresh tokens with unique `jti` claims. Calling `POST /api/v1/auth/logout` stores the `jti` in `revoked_tokens`, immediately invalidating the token.
- **RBAC Matrix:**
  - `Admin`: Full platform access + `GET /api/v1/users` & `PATCH /api/v1/users/{id}` (role & account status management).
  - `Facility Manager`: Equipment CRUD/archive, component management, quality threshold configuration, reusable preprocessing pipeline creation, ingestion & analysis.
  - `Technician`: View equipment, log maintenance records, update component inspection statuses, upload/preview sensor datasets, run quality analyses & preprocessing runs.
- **Password Reset:** `POST /api/v1/auth/password-reset/request` generates a single-use SHA-256-hashed token stored in `password_reset_tokens` with expiration (`PASSWORD_RESET_TOKEN_EXPIRE_MINUTES`).

---

## Module 02: Equipment & Asset Management
- **Categories:** `AHU`, `chiller`, `cooling tower`, `pump`, `fan`, `motor`.
- **Components:** `filter`, `coil`, `damper`, `fan`, `valve`, `sensor`.
- **Soft Archiving:** `POST /api/v1/equipment/{id}/archive` marks `is_archived=True` and `operating_status="archived"`, preserving historical maintenance, sensor datasets, quality reports, and feature summaries.
- **Detail View (`GET /api/v1/equipment/{id}`):** Aggregates equipment metadata, components, maintenance history, connected `sensor_uploads`, latest `QualityReport` trust score/grade, and latest `EquipmentFeatureSummary`.

---

## Module 03: Intelligent Sensor Data Ingestion
- **Supported Formats:** `.csv` and `.json` (array of objects or `{ "records": [...] }` / `{ "data": [...] }`), up to `MAX_UPLOAD_SIZE_MB` (default 25 MB).
- **Automated Schema & Unit Detection:** Detects timestamp columns (`timestamp`, `time`, `recorded_at`, etc.) and maps HVAC columns to `temperature`, `humidity`, `pressure`, `airflow`, `vibration`, `fan_speed`, `valve_position`, and `energy_consumption` along with engineering units (`°C`, `°F`, `%RH`, `Pa`, `kPa`, `CFM`, `mm/s`, `RPM`, `%`, `kW`, `kWh`).
- **Two-Stage Preview & Import:**
  1. `POST /api/v1/ingestion/preview` parses, validates, stores the untouched raw file on disk (`storage/uploads/`), and returns detected schema, sample rows, errors, warnings, and counts of invalid/duplicate/missing-timestamp records.
  2. `POST /api/v1/ingestion/import/{upload_id}` writes processed rows into `sensor_readings`. Invalid and duplicate rows are preserved with `is_valid=False`, `is_duplicate=True`, and `validation_issue` so **no invalid data is ever silently discarded**.
- **Sample Datasets:** See `backend/sample_data/ahu_01_sample.csv` and `backend/sample_data/ahu_01_quality_test.csv`.

---

## Module 04: Sensor Trust & Data Quality Engine
- **Detections Implemented:**
  - Missing readings and irregular timestamp gaps (`> max(max_gap_seconds, 2.5 * median_interval)`).
  - Statistical outliers using robust **Modified Z-score (MAD)** combined with **IQR** bounds.
  - Stuck sensors / constant values across consecutive points (`>= stuck_window_min_points`, ignoring expected-zero shutdown states on fans/airflow/valves/power).
  - Sudden step shifts (`> sudden_shift_sigma * local diff scale`).
  - Sustained drift via linear trend slope over time (`>= drift_slope_threshold`).
  - Inconsistent engineering units and physical range violations `[min_valid, max_valid]`.
- **Nuanced Fault Interpretation:** Unusual readings and transients include `is_potential_fault` and a `diagnostic_note` explaining operational vs. hardware-fault possibilities so normal HVAC load changes are not blindly flagged as sensor failures.
- **Transparent Quality Score (0–100):**
  $$\text{Score} = 0.25 \cdot \text{Completeness} + 0.20 \cdot \text{Validity} + 0.20 \cdot \text{Consistency} + 0.20 \cdot \text{Stability} + 0.15 \cdot \text{Timeliness}$$
- **Separation of Raw vs. Cleaned Data:** Original `sensor_readings` are never mutated; cleaned series are stored in `cleaned_sensor_readings`.
- **Predictive Engine Integration:** `GET /api/v1/quality/predictive-context/{equipment_id}` (and `quality_service.get_predictive_quality_context`) exposes the dataset trust score, per-sensor scores, and warnings to downstream predictive diagnostics before inference.

---

## Module 05: AI Data Preprocessing & Feature Engineering
- **Source Integration:** Reads Module 04 `cleaned_sensor_readings` (or Module 03 validated `sensor_readings` when configured) and enforces an optional minimum quality gate (`min_quality_score`).
- **Leakage Prevention & Time Order:**
  - Sorts strictly ascending by UTC timestamp and verifies monotonic order.
  - Uses strictly causal backward-looking rolling windows (`center=False`) and causal forward-fill (`ffill`).
  - Separates `mode="train"` (fits scaler parameters and imputation medians only on training data and persists `fitted_params` on `PreprocessingPipeline`) from `mode="inference"` (reuses saved `fitted_params` without refitting).
  - Never mutates original `sensor_readings` or uploaded raw files; writes engineered feature matrices to `storage/processed/`.
- **Generated Features:** Base sensor values, causal rolling `mean`/`std`/`min`/`max` per configured window, step `delta` and `roc_per_min` (rate of change), and cyclical time features (`time_hour_of_day`, `time_day_of_week`, `time_is_weekend`, `time_hour_sin`, `time_hour_cos`).
- **Per-Equipment Feature Summary:** Stored in `equipment_feature_summaries` and surfaced on both the Equipment Detail page and `GET /api/v1/preprocessing/equipment/{equipment_id}/summary`.
