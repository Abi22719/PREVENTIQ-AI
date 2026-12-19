import { useState } from "react";
import { Sparkles } from "lucide-react";
import { apiRequest, ApiError } from "../../api/client";
import type { GeminiAnalysisResult, GeminiTaskName } from "../../types";
import { StatusBadge } from "./StatusBadge";

function renderInsightValue(val: unknown): React.ReactNode {
  if (Array.isArray(val)) {
    return (
      <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
        {val.map((item, idx) => (
          <li key={idx} style={{ marginBottom: 4 }}>
            {typeof item === "object" && item !== null ? JSON.stringify(item) : String(item)}
          </li>
        ))}
      </ul>
    );
  }
  if (typeof val === "object" && val !== null) {
    return (
      <pre style={{ margin: "4px 0 0", padding: 8, background: "var(--bg-subtle)", borderRadius: 6, fontSize: "0.76rem", overflowX: "auto" }}>
        {JSON.stringify(val, null, 2)}
      </pre>
    );
  }
  return <span>{String(val)}</span>;
}

export function GeminiInsightPanel({
  task,
  equipmentId,
  title = "Gemini AI Synthesis",
  extraContext,
  buttonLabel = "Generate Gemini Explanation",
}: {
  task: GeminiTaskName;
  equipmentId?: number;
  title?: string;
  extraContext?: Record<string, unknown>;
  buttonLabel?: string;
}) {
  const [result, setResult] = useState<GeminiAnalysisResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const handleAnalyze = async () => {
    setBusy(true);
    setError("");
    try {
      const res = await apiRequest<GeminiAnalysisResult>("/gemini/analyze", {
        method: "POST",
        body: JSON.stringify({
          task,
          equipment_id: equipmentId || null,
          extra_context: extraContext || {},
        }),
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to invoke Gemini backend service.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card" style={{ marginBottom: 0 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span
            style={{
              width: 30,
              height: 30,
              borderRadius: 8,
              background: "var(--accent-soft)",
              color: "var(--accent)",
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            <Sparkles size={15} />
          </span>
          <div>
            <h3 className="card-title" style={{ margin: 0, fontSize: "0.95rem" }}>{title}</h3>
            <div style={{ fontSize: "0.74rem", color: "var(--text-secondary)" }}>
              Centralized Google Gemini (@google/genai) · Backend-verified &amp; grounded
            </div>
          </div>
        </div>
        <button
          type="button"
          className="btn btn-primary btn-sm"
          disabled={busy}
          onClick={() => void handleAnalyze()}
        >
          <Sparkles size={14} />
          {busy ? "Synthesizing..." : buttonLabel}
        </button>
      </div>

      {error && (
        <div className="alert alert-error" style={{ marginTop: 12, marginBottom: 0 }}>
          {error}
        </div>
      )}

      {busy && (
        <div style={{ marginTop: 14 }}>
          <div className="skeleton" style={{ height: 14, width: "65%", marginBottom: 8 }} />
          <div className="skeleton" style={{ height: 14, width: "88%" }} />
        </div>
      )}

      {!busy && result && (
        <div style={{ marginTop: 14, display: "grid", gap: 10, borderTop: "1px solid var(--border)", paddingTop: 12 }}>
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <StatusBadge
              status={result.used_gemini ? "online" : "warning"}
              label={result.used_gemini ? `Gemini (${result.model})` : `Fallback (${result.error_code || "offline"})`}
            />
            <span style={{ fontSize: "0.76rem", color: "var(--text-secondary)" }}>{result.grounding_notice}</span>
          </div>

          {result.error_message && !result.used_gemini && (
            <div className="alert alert-warning" style={{ marginBottom: 0 }}>
              {result.error_message}
            </div>
          )}

          {Object.keys(result.analysis || {}).length > 0 && (
            <div style={{ display: "grid", gap: 8, fontSize: "0.84rem" }}>
              {Object.entries(result.analysis).map(([k, v]) => (
                <div
                  key={k}
                  style={{
                    background: "var(--bg-subtle)",
                    border: "1px solid var(--border)",
                    borderRadius: 8,
                    padding: "9px 12px",
                  }}
                >
                  <div style={{ fontSize: "0.72rem", fontWeight: 600, textTransform: "uppercase", color: "var(--text-secondary)", marginBottom: 2 }}>
                    {k.replace(/_/g, " ")}
                  </div>
                  <div style={{ color: "var(--text-primary)" }}>{renderInsightValue(v)}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
