# PREVENTIQ AI — System Architecture

## End-to-End Platform Architecture (Modules 01–18)

```mermaid
flowchart TB
    UI["React + TypeScript SPA<br/>(Protected Routes, Recharts, SVG Knowledge Graph, Notification Bell)"]
    API["FastAPI Unified REST API (/api/v1/* + /docs Swagger/OpenAPI)<br/>JWT Auth & RBAC (Admin, Facility Manager, Technician) + Global Error Handlers"]
    DB[("Shared Relational DB<br/>SQLite (Local) / PostgreSQL (AWS RDS)<br/>Managed by Alembic Migrations")]
    FS[("Local Storage / AWS EFS<br/>Raw Uploads, Engineered Features, Joblib Models")]

    UI -->|"HTTPS / Bearer JWT"| API

    subgraph Core["Modules 01–05: Security, Assets & Data Trust"]
        M01["M01: Auth, JWT & RBAC"]
        M02["M02: Equipment & Asset Hub"]
        M03["M03: Sensor Data Ingestion"]
        M04["M04: Sensor Trust Engine"]
        M05["M05: AI Preprocessing & Features"]
    end

    subgraph Intel["Modules 06–12: Detection, Forecasting, Explainability & Reasoning"]
        M06["M06: Multi-Model Fault Detection<br/>(Isolation Forest + XGBoost/RF)"]
        M07["M07: Open-Set Investigation"]
        M08["M08: Forecasting & Uncertainty"]
        M09["M09: SHAP Explainability & Reliability"]
        M10["M10: Rule-Based Causal Investigation"]
        M11["M11: Bayesian Multi-Hypothesis"]
        M12["M12: NetworkX Knowledge Graph"]
    end

    subgraph Ops["Modules 13–18: Twin, Simulation, Optimization & Learning"]
        M13["M13: Equipment Digital Twin"]
        M14["M14: Counterfactual Monte Carlo Sim"]
        M15["M15: Calibration & Validation"]
        M16["M16: OR-Tools Maintenance Optimizer"]
        M17["M17: Work Orders, Inventory & Calendar"]
        M18["M18: Outcome Verification & Retraining"]
        GOV["Platform Notifications & System Audit Trail"]
    end

    API --> Core --> DB
    API --> Intel --> DB
    API --> Ops --> DB
    M03 --> FS
    M05 --> FS
    M06 --> FS
    M18 --> FS
```

## Complete Integrated Decision Workflow

1. **Authentication & Asset Registration (M01–M02):** Users authenticate via JWT; managers register HVAC assets and components.
2. **Data Ingestion, Trust & Feature Prep (M03–M05):** Raw CSV/JSON files are stored untouched; processed readings preserve invalid/duplicate flags; Trust Engine scores quality and builds separate cleaned telemetry; causal features are engineered without future leakage.
3. **Detection, Investigation & Forecasting (M06–M12):** Isolation Forest + XGBoost/RF detect anomalies; open-set gating isolates unknown patterns; SHAP explains attributions; rule-based Causal Investigation, Bayesian Diagnosis, and Knowledge Graph trace competing causes; Forecasting projects uncertainty intervals.
4. **Digital Twin, Simulation & Calibration (M13–M15):** Software twin separates measured, estimated, and simulated state; Monte Carlo simulator evaluates counterfactual interventions; independent validation checks simulator error against separate measured datasets.
5. **Optimization, Operations & Continuous Learning (M16–M18):** OR-Tools recommends options within budget/hour limits; human managers approve plans and dispatch work orders; technicians record findings and before/after telemetry; verified ground truth feeds controlled retraining with Admin deployment approval and rollback.
