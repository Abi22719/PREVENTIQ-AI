# PREVENTIQ AI — Predictive HVAC & Industrial Asset Intelligence

PREVENTIQ AI is an integrated full-stack platform (FastAPI + SQLAlchemy/Alembic + React/TypeScript) implementing **Modules 01 through 18**:

- **Module 01:** User Authentication, JWT Security, Stateful Logout, Password Reset, and Role-Based Access Control (`Admin`, `Facility Manager`, `Technician`)
- **Module 02:** HVAC Equipment & Asset Management (AHUs, chillers, cooling towers, pumps, fans, motors, components, and maintenance history)
- **Module 03:** Intelligent Sensor Data Ingestion (CSV/JSON upload, schema/unit detection, pre-import preview, full error/duplicate/missing-timestamp preservation)
- **Module 04:** Sensor Trust & Data Quality Engine (missing gaps, irregular timestamps, MAD Z-score + IQR outliers, stuck sensors, sudden shifts, drift, configurable thresholds, separate cleaned dataset, predictive-engine context API)
- **Module 05:** AI Data Preprocessing & Feature Engineering (causal missing-value imputation, resampling, rolling statistics, rate-of-change, cyclical time features, train/inference scaler reuse without future-data leakage, per-equipment feature summaries)
- **Module 06:** Multi-Model HVAC Fault Detection (Isolation Forest anomaly detection + XGBoost/RandomForest fault classification, model registry, evaluation metrics, missing-feature & class-imbalance handling)
- **Module 07:** Fault Classification & Open-Set Fault Investigation (confidence & centroid-distance novelty gating, `unknown_requires_investigation` queue, technician ground-truth confirmation)
- **Module 08:** Failure Forecasting & Uncertainty Engine (damped trend forecasting, quality-adjusted prediction intervals, conditional RUL bounds, backtesting evaluation)
- **Module 09:** Model Explainability & Reliability (SHAP `TreeExplainer` global & local attributions, precision/recall/F1/PR-AUC/confusion matrix, false-alarm & missed-detection tracking, model disagreement, separated reliability panel)
- **Module 10:** Causal Failure Investigation (configurable engineering rules, competing component root-cause hypotheses, supporting/contradicting evidence, distinguishing measurements, technician confirm/reject workflow)
- **Module 11:** Bayesian Multi-Hypothesis Diagnosis (sequential belief updating from sensor & technician evidence, missing/conflicting evidence handling, uncalibrated likelihood framing)
- **Module 12:** Failure Propagation & Knowledge Graph (NetworkX-backed HVAC asset/component/sensor/fault/maintenance graph, verified vs. hypothetical edges, propagation path tracing)
- **Module 13:** Equipment Digital Twin (AHU template, live sensor synchronization, separated measured/estimated/simulated state, stale/incomplete warnings)
- **Module 14:** Counterfactual & Consequence Simulator (baseline vs. maintenance scenarios, Monte Carlo uncertainty intervals, sensitivity analysis, clear simulated labeling)
- **Module 15:** Simulation Calibration & Validation (historical parameter calibration, enforced separate validation dataset, MAE/RMSE/MAPE metrics, poor-performance detection)
- **Module 16:** Multi-Objective Maintenance Optimizer (OR-Tools MILP optimization over cost/downtime/energy/risk, budget & deadline constraints, mandatory human approval)
- **Module 17:** Maintenance Operations & Resource Planning (work orders, manager approval gate, technician availability, spare parts inventory, schedule calendar, audit trail, asset history integration)
- **Module 18:** Outcome Verification & Continuous Learning (before/after telemetry outcomes, strict ground-truth verification gate, controlled retraining, Admin deployment approval & rollback)
- **Cross-Cutting Platform Governance:** Persistent Notifications Bell (`/api/v1/notifications`), Unified System Audit Trail (`/api/v1/audit-logs`), Global JSON Error Handlers, Swagger/OpenAPI (`/docs`), Docker Compose, and AWS ECS/RDS/EFS reference templates.
- **Eight Advanced Industrial Intelligence Modules (`docs/EIGHT_INTELLIGENCE_MODULES.md`):**
  - **AI Failure Investigation Agent (`/investigation-agent`):** Evidence-scored competing hypotheses, missing-evidence tracking, and confidence grading.
  - **What-If Decision Intelligence (`/what-if`):** Interactive scenario comparisons for delay, filter replacement, fan continuation, and temperature stress.
  - **Energy & Carbon Intelligence (`/energy-carbon`):** kWh consumption, avoidable wastage, configurable emission factors (kg CO2e), and scenario savings.
  - **Sensor vs Equipment Failure Intelligence (`/sensor-diagnostics`):** Separates faulty/frozen/disconnected sensors from mechanical faults.
  - **Equipment Health History & Failure Memory (`/health-history`):** Chronological asset timeline separating confirmed repairs from suspected hypotheses.
  - **Early Warning & Risk Escalation (`/early-warnings`):** Multi-level `NORMAL`/`ATTENTION`/`WARNING`/`CRITICAL` alerting and acknowledgement.
  - **Technician AI Copilot (`/copilot`):** Grounded Q&A backed strictly by telemetry, history, and approved SOPs.
  - **Edge & Offline Intelligence (`/edge-monitoring`):** Offline sensor buffering, local threshold alerts, and duplicate-safe cloud sync.

---

## Architecture Diagram

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full Mermaid system diagram and end-to-end data/decision flow.

```text
React + TypeScript (Vite / Nginx) ──▶ FastAPI (/api/v1/*, /docs) ──▶ SQLite / AWS RDS PostgreSQL
                                              │
                                              ├──▶ OR-Tools / XGBoost / SHAP / NetworkX / Scikit-learn
                                              └──▶ Local Storage / AWS EFS (uploads, processed, models)
```

---

## Project Structure

```text
Preventiq AI/
├── backend/
│   ├── alembic/                  # Database migrations
│   ├── app/
│   │   ├── api/v1/               # FastAPI routers (auth, users, equipment, ingestion, quality, preprocessing)
│   │   ├── core/                 # Config, SQLAlchemy engine, JWT & bcrypt security
│   │   ├── models/               # Shared SQLAlchemy ORM models across Modules 01–05
│   │   ├── schemas/              # Pydantic v2 request/response models
│   │   ├── services/             # Reusable business logic services
│   │   └── main.py               # Unified FastAPI application
│   ├── sample_data/              # Sample HVAC CSV datasets for ingestion & trust testing
│   ├── tests/                    # Pytest integration & unit test suite
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/                  # Typed API client with JWT refresh
│   │   ├── components/           # Layout & ProtectedRoute (RBAC)
│   │   ├── context/              # AuthContext
│   │   ├── pages/                # Login, Register, Reset Password, Profile, Admin Users, Equipment, Ingestion, Quality, Preprocessing
│   │   └── types/                # Shared TypeScript interfaces
│   ├── .env.example
│   └── package.json
└── docs/
    ├── MODULES_01_TO_05.md       # Technical architecture & documentation (Modules 01–05)
    ├── MODULES_06_TO_10.md       # Technical architecture & documentation (Modules 06–10)
    ├── MODULES_11_TO_15.md       # Technical architecture & documentation (Modules 11–15)
    ├── MODULES_16_TO_18.md       # Technical architecture & documentation (Modules 16–18)
    └── EIGHT_INTELLIGENCE_MODULES.md  # Advanced industrial intelligence upgrade documentation
```

---

## Setup Instructions

### 1. Backend Setup (FastAPI + Alembic)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

- FastAPI OpenAPI docs: `http://127.0.0.1:8000/docs`
- Health check: `http://127.0.0.1:8000/health`

### 2. Frontend Setup (React + Vite)

```powershell
cd frontend
npm install
copy .env.example .env
npm run dev
```

- Frontend URL: `http://localhost:5173` (proxies `/api` to `http://127.0.0.1:8000`).

---

## Development Seed Accounts (`SEED_DEFAULT_USERS=true`)

| Role | Email | Password |
| :--- | :--- | :--- |
| **Admin** | `admin@preventiq.ai` | `Admin@1234` |
| **Facility Manager** | `manager@preventiq.ai` | `Manager@1234` |
| **Technician** | `tech@preventiq.ai` | `Tech@1234` |

> Disable `SEED_DEFAULT_USERS=false` in `.env` for production deployments and set a strong `SECRET_KEY`.

---

## Running Tests & Build Checks

### Backend Tests (`pytest`)
```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```

### Frontend Typecheck, Tests & Production Build
```powershell
cd frontend
npm test
npm run build
```

### Docker & AWS Deployment (Optional)
- Local multi-container stack (PostgreSQL + Backend + Nginx Frontend): `docker compose up --build`
- AWS ECS Fargate / RDS / EFS guide & task definition: [deploy/aws/DEPLOYMENT_AWS.md](deploy/aws/DEPLOYMENT_AWS.md)
