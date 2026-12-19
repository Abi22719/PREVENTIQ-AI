import { generateStructuredAnalysis } from "./geminiService.mjs";

const SENSITIVE_KEYS = new Set([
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
]);

export function sanitizeContext(value) {
  if (Array.isArray(value)) {
    return value.map((item) => sanitizeContext(item));
  }
  if (value && typeof value === "object") {
    const out = {};
    for (const [k, v] of Object.entries(value)) {
      if (SENSITIVE_KEYS.has(k.toLowerCase())) continue;
      out[k] = sanitizeContext(v);
    }
    return out;
  }
  return value;
}

const TASK_PROMPTS = {
  investigation_agent: (ctx) => `
Analyze the supplied HVAC abnormal telemetry, equipment metadata, and historical incidents.
Return JSON with exact keys:
{
  "executive_summary": "concise technical summary separating observed anomalies from unconfirmed hypotheses",
  "cause_explanations": [{"cause_name": "string", "reasoning": "evidence-based hypothesis explanation without claiming confirmation"}],
  "missing_evidence_assessment": "summary of missing sensors or records",
  "recommended_inspection_narrative": ["step 1", "step 2"],
  "confidence_rationale": "why this confidence score applies"
}
Context: ${JSON.stringify(ctx)}
`,

  what_if: (ctx) => `
Explain the simulated What-If maintenance decision comparison below.
Remember: every scenario value is a SIMULATED ESTIMATE, not a measured real-world guarantee.
Return JSON with exact keys:
{
  "decision_summary": "concise executive comparison of lowest cost, downtime, and risk scenarios",
  "tradeoff_analysis": "how delaying maintenance vs replacing/inspecting impacts energy, cost, and operational risk",
  "uncertainty_caveat": "explicit statement distinguishing simulated estimates from measured results",
  "recommended_next_step": "human-supervised decision recommendation"
}
Context: ${JSON.stringify(ctx)}
`,

  energy_carbon: (ctx) => `
Explain the calculated energy consumption, wastage, CO2e footprint, and efficiency score using the configured emission factor.
Return JSON with exact keys:
{
  "sustainability_summary": "concise explanation of energy kWh, wastage, and kg CO2e emissions",
  "wastage_drivers": ["driver 1", "driver 2"],
  "savings_opportunity_note": "explanation of potential kWh and carbon reduction if corrective maintenance is performed",
  "estimation_boundary": "note referencing configured emission factor source and estimated values"
}
Context: ${JSON.stringify(ctx)}
`,

  sensor_diagnostics: (ctx) => `
Analyze the diagnostic separation between sensor reliability issues (frozen, missing, comms error) and genuine equipment malfunctions.
Never classify a faulty or disconnected sensor as a confirmed equipment failure.
Return JSON with exact keys:
{
  "diagnostic_summary": "overview distinguishing sensor-side vs equipment-side evidence",
  "priority_verification_actions": ["verification step 1", "verification step 2"],
  "reliability_caveat": "reminder not to dispatch mechanical repairs on faulty sensor streams alone"
}
Context: ${JSON.stringify(ctx)}
`,

  health_history: (ctx) => `
Summarize this equipment's chronological failure memory, distinguishing confirmed repairs/replacements from suspected hypotheses.
Return JSON with exact keys:
{
  "history_summary": "concise narrative of equipment lifecycle, faults, and verified repair outcomes",
  "recurring_risk_themes": ["theme 1", "theme 2"],
  "certainty_distinction": "explicit separation of verified repair outcomes vs suspected past hypotheses"
}
Context: ${JSON.stringify(ctx)}
`,

  early_warning: (ctx) => `
Explain why this equipment received its Early Warning classification (NORMAL, ATTENTION, WARNING, or CRITICAL) based strictly on configured thresholds, criticality, and anomaly evidence.
Return JSON with exact keys:
{
  "alert_explanation": "clear operator-friendly explanation of the warning level and escalation",
  "threshold_context": "how criticality and anomaly rate triggered this status",
  "recommended_operator_action": "next safe human action"
}
Context: ${JSON.stringify(ctx)}
`,

  copilot: (ctx) => `
Answer the technician's question using ONLY the supplied equipment telemetry, failure history, and approved technical SOP documents.
If evidence is insufficient, set "insufficient_evidence": true and state what is missing without inventing readings or document references.
Return JSON with exact keys:
{
  "problem_summary": "direct grounded answer to technician question",
  "supporting_sensor_evidence": ["fact 1 from telemetry"],
  "relevant_historical_incidents": ["fact from history"],
  "recommended_inspection_steps": ["step 1", "step 2"],
  "document_references_used": ["DOC-CODE: section"],
  "confidence_or_limitations": "explicit evidence scope and any gaps",
  "insufficient_evidence": false
}
Context: ${JSON.stringify(ctx)}
`,

  investigation_report: (ctx) => `
Generate a formal, structured engineering Failure Investigation Report strictly from supplied evidence.
Return JSON with exact keys:
{
  "report_title": "formal title",
  "executive_overview": "evidence-grounded summary",
  "suspected_causes_analysis": [{"cause": "string", "evidence": ["string"], "status": "suspected_unconfirmed"}],
  "missing_evidence": ["string"],
  "confidence_statement": "string",
  "recommended_inspection_activities": ["string"]
}
Context: ${JSON.stringify(ctx)}
`,
};

export async function handleGeminiRequest(payload) {
  const task = payload?.task;
  if (!task || !TASK_PROMPTS[task]) {
    return {
      ok: false,
      error_code: "INVALID_TASK",
      error: `Unsupported Gemini task '${task}'.`,
    };
  }

  const sanitized = sanitizeContext(payload.context || {});
  const prompt = TASK_PROMPTS[task](sanitized);
  const result = await generateStructuredAnalysis({
    prompt,
    model: payload?.model || process.env.GEMINI_MODEL || "gemini-3.5-flash-lite",
  });
  return {
    ...result,
    task,
  };
}
