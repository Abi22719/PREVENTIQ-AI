import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Optional

from app.core.config import BASE_DIR, settings


BRIDGE_SCRIPT = BASE_DIR / "gemini_engine" / "run_gemini.mjs"

SENSITIVE_KEYS = {
    "email",
    "password",
    "hashed_password",
    "token",
    "access_token",
    "refresh_token",
    "secret",
    "api_key",
    "gemini_api_key",
    "authorization",
    "phone",
}

REQUIRED_KEYS_BY_TASK: dict[str, set[str]] = {
    "investigation_agent": {"executive_summary", "confidence_rationale"},
    "what_if": {"decision_summary", "tradeoff_analysis", "uncertainty_caveat"},
    "energy_carbon": {"sustainability_summary", "estimation_boundary"},
    "sensor_diagnostics": {"diagnostic_summary", "reliability_caveat"},
    "health_history": {"history_summary", "certainty_distinction"},
    "early_warning": {"alert_explanation", "recommended_operator_action"},
    "copilot": {"problem_summary", "confidence_or_limitations"},
    "investigation_report": {"report_title", "executive_overview", "confidence_statement"},
}


def sanitize_context(value: Any) -> Any:
    """Strip any PII, credentials, or secrets before sending context to Gemini."""
    if isinstance(value, list):
        return [sanitize_context(item) for item in value]
    if isinstance(value, dict):
        return {
            k: sanitize_context(v)
            for k, v in value.items()
            if str(k).lower() not in SENSITIVE_KEYS
        }
    return value


def get_gemini_status() -> dict[str, Any]:
    configured = bool((settings.GEMINI_API_KEY or "").strip())
    node_available = shutil.which("node") is not None and BRIDGE_SCRIPT.exists()
    enabled = bool(settings.GEMINI_ENABLED and configured and node_available)
    note = (
        "Centralized Google Gemini (@google/genai) engine active on backend."
        if enabled
        else "Gemini backend disabled, unconfigured, or Node SDK runtime missing; deterministic fallback active."
    )
    return {
        "enabled": enabled,
        "configured": configured,
        "model": settings.GEMINI_MODEL,
        "sdk": "@google/genai",
        "note": note,
    }


def _validate_ai_output(task: str, data: Any) -> tuple[bool, Optional[str]]:
    if not isinstance(data, dict):
        return False, "Gemini returned non-object JSON payload."
    required = REQUIRED_KEYS_BY_TASK.get(task, set())
    missing = [k for k in required if k not in data or data[k] in (None, "")]
    if missing:
        return False, f"Gemini output missing required validated fields: {', '.join(missing)}"
    return True, None


def run_gemini_task(
    task: str,
    context: dict[str, Any],
    *,
    allow_live_call: bool = True,
) -> dict[str, Any]:
    """
    Invoke the centralized Node @google/genai engine cleanly and safely.
    Always validates AI JSON outputs and returns structured fallback status on error/rate-limit.
    """
    status_info = get_gemini_status()
    if not allow_live_call or not status_info["enabled"]:
        return {
            "ok": False,
            "used_gemini": False,
            "task": task,
            "model": settings.GEMINI_MODEL,
            "provider": "deterministic-fallback",
            "analysis": {},
            "fallback_used": True,
            "error_code": "GEMINI_DISABLED" if not status_info["enabled"] else "SKIPPED",
            "error_message": None,
        }

    node_bin = shutil.which("node")
    if not node_bin or not BRIDGE_SCRIPT.exists():
        return {
            "ok": False,
            "used_gemini": False,
            "task": task,
            "model": settings.GEMINI_MODEL,
            "provider": "deterministic-fallback",
            "analysis": {},
            "fallback_used": True,
            "error_code": "NODE_RUNTIME_MISSING",
            "error_message": "Node runtime or gemini_engine bridge not found.",
        }

    safe_payload = {
        "task": task,
        "model": settings.GEMINI_MODEL,
        "context": sanitize_context(context),
    }

    child_env = os.environ.copy()
    child_env["GEMINI_API_KEY"] = settings.GEMINI_API_KEY
    child_env["GEMINI_MODEL"] = settings.GEMINI_MODEL
    child_env["GEMINI_MAX_RETRIES"] = str(settings.GEMINI_MAX_RETRIES)

    try:
        proc = subprocess.run(
            [node_bin, str(BRIDGE_SCRIPT)],
            input=json.dumps(safe_payload, default=str),
            text=True,
            capture_output=True,
            timeout=settings.GEMINI_TIMEOUT_SECONDS,
            env=child_env,
            encoding="utf-8",
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "used_gemini": False,
            "task": task,
            "model": settings.GEMINI_MODEL,
            "provider": "deterministic-fallback",
            "analysis": {},
            "fallback_used": True,
            "error_code": "GEMINI_TIMEOUT",
            "error_message": f"Gemini SDK timed out after {settings.GEMINI_TIMEOUT_SECONDS}s.",
        }
    except Exception as exc:
        return {
            "ok": False,
            "used_gemini": False,
            "task": task,
            "model": settings.GEMINI_MODEL,
            "provider": "deterministic-fallback",
            "analysis": {},
            "fallback_used": True,
            "error_code": "BRIDGE_EXEC_ERROR",
            "error_message": str(exc),
        }

    raw_out = (proc.stdout or "").strip()
    try:
        parsed = json.loads(raw_out)
    except Exception:
        return {
            "ok": False,
            "used_gemini": False,
            "task": task,
            "model": settings.GEMINI_MODEL,
            "provider": "deterministic-fallback",
            "analysis": {},
            "fallback_used": True,
            "error_code": "INVALID_BRIDGE_OUTPUT",
            "error_message": (proc.stderr or raw_out or "Invalid output from Gemini SDK bridge.")[:400],
        }

    if not parsed.get("ok"):
        return {
            "ok": False,
            "used_gemini": False,
            "task": task,
            "model": parsed.get("model", settings.GEMINI_MODEL),
            "provider": "deterministic-fallback",
            "analysis": {},
            "fallback_used": True,
            "error_code": parsed.get("error_code", "GEMINI_API_ERROR"),
            "error_message": str(parsed.get("error", "Gemini request failed"))[:500],
        }

    ai_data = parsed.get("data")
    valid, val_err = _validate_ai_output(task, ai_data)
    if not valid:
        return {
            "ok": False,
            "used_gemini": False,
            "task": task,
            "model": parsed.get("model", settings.GEMINI_MODEL),
            "provider": "deterministic-fallback",
            "analysis": {},
            "fallback_used": True,
            "error_code": "OUTPUT_VALIDATION_FAILED",
            "error_message": val_err,
        }

    return {
        "ok": True,
        "used_gemini": True,
        "task": task,
        "model": parsed.get("model", settings.GEMINI_MODEL),
        "provider": parsed.get("provider", "google-gemini-genai"),
        "analysis": ai_data,
        "fallback_used": False,
        "error_code": None,
        "error_message": None,
    }
