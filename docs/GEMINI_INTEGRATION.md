# Google Gemini API Integration (`@google/genai`) — PREVENTIQ AI

## Architecture & Security

PREVENTIQ AI integrates Google Gemini centrally on the **backend only** using the official **Google Gen AI JavaScript SDK (`@google/genai`)**:

- **Secret Management:** `GEMINI_API_KEY`, `GEMINI_MODEL` (`gemini-3.5-flash-lite`), `GEMINI_ENABLED`, `GEMINI_TIMEOUT_SECONDS`, and `GEMINI_MAX_RETRIES` live exclusively in `backend/.env` (`backend/app/core/config.py`). No Gemini key ever enters `frontend/` source code, Vite `VITE_*` variables, or browser JavaScript bundles.
- **Centralized Node SDK Runtime (`backend/gemini_engine/`):**
  - `package.json`: Installs `@google/genai` (`^1.0.0`).
  - `geminiService.mjs`: Initializes `new GoogleGenAI({ apiKey })`, enforces strict system instructions (never fabricate telemetry or confirmed outcomes), enforces JSON responses, and retries transient `429` / `503` errors with exponential backoff.
  - `geminiController.mjs`: Recursively strips sensitive fields (`email`, `password`, `token`, `api_key`, etc.) before sending context and dispatches all 8 structured prompts.
  - `run_gemini.mjs`: Secure backend bridge invoked via `stdin`/`stdout` by FastAPI.
- **FastAPI Backend Service & Routes:**
  - `backend/app/services/gemini_service.py`: Sanitizes payloads, invokes `@google/genai`, validates returned JSON fields against `REQUIRED_KEYS_BY_TASK`, and degrades cleanly to deterministic grounded logic if offline or rate-limited.
  - `backend/app/api/v1/gemini.py`: Exposes `GET /api/v1/gemini/status` and `POST /api/v1/gemini/analyze` with JWT authentication and unified audit logging.

## Integrated Intelligence Modules

1. **AI Failure Investigation Agent** (`investigation_agent_service.py` + `InvestigationAgentPage.tsx`)
2. **What-If Decision Intelligence** (`POST /api/v1/gemini/analyze` + `WhatIfDecisionPage.tsx`)
3. **Energy & Carbon Intelligence** (`POST /api/v1/gemini/analyze` + `EnergyCarbonPage.tsx`)
4. **Sensor Diagnostics** (`POST /api/v1/gemini/analyze` + `SensorDiagnosticsPage.tsx`)
5. **Equipment Health History** (`POST /api/v1/gemini/analyze` + `EquipmentHealthHistoryPage.tsx`)
6. **Early Warning & Risk Escalation** (`early_warning_service.py` + `EarlyWarningPage.tsx`)
7. **Technician AI Copilot** (`copilot_service.py` + `CopilotPage.tsx`)
8. **Investigation Reports** (`POST /api/v1/gemini/analyze` task `investigation_report` + `InvestigationAgentPage.tsx`)

## Setup Instructions

```powershell
# 1. Install @google/genai backend SDK
cd backend/gemini_engine
npm install

# 2. Configure backend/.env (already populated locally; copy from .env.example on fresh setups)
# GEMINI_API_KEY="your-key"
# GEMINI_MODEL="gemini-3.5-flash-lite"
```
