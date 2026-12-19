# PREVENTIQ AI — Eight Advanced Industrial Intelligence Modules

This document describes the eight industrial decision-intelligence modules integrated directly into the existing **PREVENTIQ AI** FastAPI + SQLAlchemy + React/TypeScript platform.

## Integrated Modules Overview

1. **AI Failure Investigation Agent (`/investigation-agent`, API `/api/v1/investigation-agent`)**
   - Automatically inspects recent anomaly runs and telemetry alongside equipment specs and failure memory (`health_history_service`).
   - Ranks competing root-cause hypotheses with supporting evidence, explicitly tracks missing evidence/data gaps, and assigns evidence-weighted confidence.
   - Always marks AI causes as unconfirmed hypotheses (`hypothesis_disclaimer`) requiring human inspection.

2. **What-If Decision Intelligence (`/what-if`, API `/api/v1/what-if/evaluate`)**
   - Evaluates interactive scenarios (`delay maintenance`, `replace filter`, `continue fan`, `operating temperature increase`) built atop the Counterfactual Simulator.
   - Highlights lowest estimated cost, lowest downtime, and lowest residual risk with uncertainty ranges and explicit simulated-estimate disclosures.

3. **Energy & Carbon Intelligence (`/energy-carbon`, API `/api/v1/energy-carbon`)**
   - Computes daily, weekly, or monthly energy consumption (kWh), avoidable wastage, configurable grid CO2e emissions (`CarbonConfig`), efficiency indicators, and before/after maintenance energy savings.
   - Interactive line and equipment-comparison bar charts track energy and carbon footprint with documented emission-factor sources.

4. **Sensor Failure vs Equipment Failure Intelligence (`/sensor-diagnostics`, API `/api/v1/sensor-diagnostics`)**
   - Separates abnormal telemetry into 6 categories: `genuine_equipment_malfunction`, `faulty_sensor`, `sensor_communication_failure`, `missing_sensor_data`, `temporary_operating_condition_change`, and `unknown_or_insufficient_evidence`.
   - Detects frozen sensors, impossible values, missing data, and peer correlations so sensor faults are never automatically treated as mechanical failures.

5. **Equipment Health History & Failure Memory (`/health-history`, API `/api/v1/health-history/{equipment_id}`)**
   - Aggregates installation records, anomaly detections, AI investigation reports, work orders, component replacements, and verified outcome feedback into a chronological asset timeline with recurring pattern detection.
   - Clearly distinguishes `confirmed_fact` / `verified_outcome` from `suspected_hypothesis`.

6. **Early Warning & Risk Escalation (`/early-warnings`, API `/api/v1/early-warnings`)**
   - Classifies assets into `NORMAL`, `ATTENTION`, `WARNING`, or `CRITICAL` based on configurable anomaly rates, trend slopes, persistence, and equipment criticality, with alert acknowledgement and audit logging.

7. **Technician AI Copilot (`/copilot`, API `/api/v1/copilot`)**
   - Grounded Q&A assistant anchored exclusively to live asset telemetry, failure history, and approved technical SOP documents (`TechnicalDocument`).
   - Returns structured 7-part responses (problem summary, equipment specs, sensor evidence, historical incidents, inspection steps, SOP references, confidence/gaps), supports technician feedback/observations, and flags insufficient evidence rather than fabricating data.

8. **Edge & Offline Intelligence (`/edge-monitoring`, API `/api/v1/edge`)**
   - Manages local `EdgeGateway` connectivity status (`online`/`offline`), buffers incoming readings in `OfflineSensorBuffer` with lightweight local threshold alerts, blocks sync during WAN outages, and synchronizes safely to `SensorReading` with UUID deduplication and conflict detection (`EdgeSyncLog`).
   - Hardware boundary: gateway connectivity toggles and edge ingestion simulate industrial field gateway telemetry when physical edge hardware is absent.
