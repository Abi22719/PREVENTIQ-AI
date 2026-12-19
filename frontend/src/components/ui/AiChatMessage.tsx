import { Bot, Check, Copy, FileText, ThumbsUp, User } from "lucide-react";
import { useState } from "react";
import type { CopilotMessage } from "../../types";
import { StatusBadge } from "./StatusBadge";

export function AiChatMessage({
  message,
  observationValue,
  onObservationChange,
  onFeedback,
}: {
  message: CopilotMessage;
  observationValue?: string;
  onObservationChange?: (val: string) => void;
  onFeedback?: (feedback: "helpful" | "incomplete" | "inaccurate") => void;
}) {
  const [copied, setCopied] = useState(false);
  const isUser = message.role === "user";
  const sr = message.structured_response;

  const handleCopy = async () => {
    const text = sr
      ? [
          `Problem Summary: ${sr.problem_summary}`,
          `Supporting Sensor Evidence:\n- ${sr.supporting_sensor_evidence.join("\n- ")}`,
          `Recommended Inspection Steps:\n- ${sr.recommended_inspection_steps.join("\n- ")}`,
          `References: ${sr.document_references.map((d) => `${d.doc_code} (${d.section_title})`).join(", ") || "None"}`,
        ].join("\n\n")
      : message.question_text;
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore clipboard errors in headless environments
    }
  };

  if (isUser) {
    return (
      <div style={{ display: "flex", justifyContent: "flex-end", marginBottom: 12 }}>
        <div
          style={{
            maxWidth: "82%",
            background: "var(--accent)",
            color: "#FFFFFF",
            padding: "11px 15px",
            borderRadius: "14px 14px 4px 14px",
            boxShadow: "var(--shadow-sm)",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: "0.72rem", opacity: 0.85, marginBottom: 4 }}>
            <User size={12} />
            <span>Technician</span>
            <span>·</span>
            <span>{new Date(message.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
          </div>
          <div style={{ fontSize: "0.88rem" }}>{message.question_text}</div>
        </div>
      </div>
    );
  }

  return (
    <div style={{ display: "flex", justifyContent: "flex-start", marginBottom: 14 }}>
      <div
        style={{
          maxWidth: "94%",
          width: "100%",
          background: "var(--bg-surface)",
          border: "1px solid var(--border)",
          padding: "16px 18px",
          borderRadius: "14px 14px 14px 4px",
          boxShadow: "var(--shadow-sm)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span
              style={{
                width: 26,
                height: 26,
                borderRadius: 7,
                background: "var(--accent-soft)",
                color: "var(--accent)",
                display: "inline-flex",
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              <Bot size={15} />
            </span>
            <strong style={{ fontSize: "0.86rem" }}>PreventIQ Technician Copilot</strong>
            {sr?.ai_engine && <StatusBadge status="info" tone="info" label={sr.ai_engine} />}
            <span className="mono" style={{ fontSize: "0.72rem", color: "var(--text-muted)" }}>
              {new Date(message.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
            </span>
            {message.technician_feedback && <StatusBadge status={message.technician_feedback} />}
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => void handleCopy()}>
            {copied ? <Check size={13} /> : <Copy size={13} />}
            {copied ? "Copied" : "Copy"}
          </button>
        </div>

        {sr && (
          <div style={{ display: "grid", gap: 10, fontSize: "0.855rem" }}>
            {sr.insufficient_evidence && (
              <div className="alert alert-warning" style={{ marginBottom: 0 }}>
                Insufficient Evidence Flagged — Response strictly excludes fabricated equipment specs or telemetry.
              </div>
            )}

            <div style={{ padding: "10px 12px", background: "var(--bg-subtle)", borderRadius: 8, border: "1px solid var(--border)" }}>
              <div style={{ fontSize: "0.72rem", fontWeight: 600, color: "var(--text-secondary)", textTransform: "uppercase", marginBottom: 3 }}>
                Problem Summary
              </div>
              <div style={{ color: "var(--text-primary)" }}>{sr.problem_summary}</div>
            </div>

            <div className="grid-2" style={{ gap: 12 }}>
              <div>
                <div style={{ fontWeight: 600, fontSize: "0.8rem", color: "var(--text-secondary)", marginBottom: 4 }}>
                  Supporting Sensor Evidence
                </div>
                <ul style={{ margin: 0, paddingLeft: 18 }}>
                  {sr.supporting_sensor_evidence.map((ev, i) => (
                    <li key={i} style={{ marginBottom: 3 }}>{ev}</li>
                  ))}
                </ul>
              </div>
              <div>
                <div style={{ fontWeight: 600, fontSize: "0.8rem", color: "var(--text-secondary)", marginBottom: 4 }}>
                  Relevant Historical Incidents
                </div>
                <ul style={{ margin: 0, paddingLeft: 18 }}>
                  {sr.relevant_historical_incidents.map((h, i) => (
                    <li key={i} style={{ marginBottom: 3 }}>{h}</li>
                  ))}
                </ul>
              </div>
            </div>

            <div>
              <div style={{ fontWeight: 600, fontSize: "0.8rem", color: "var(--text-secondary)", marginBottom: 4 }}>
                Recommended Inspection Steps
              </div>
              <ol style={{ margin: 0, paddingLeft: 20 }}>
                {sr.recommended_inspection_steps.map((s, i) => (
                  <li key={i} style={{ marginBottom: 4 }}>{s}</li>
                ))}
              </ol>
            </div>

            <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
              <span style={{ fontSize: "0.78rem", fontWeight: 600, color: "var(--text-secondary)" }}>
                Document References:
              </span>
              {sr.document_references.length === 0 ? (
                <span style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>None matched</span>
              ) : (
                sr.document_references.map((d) => (
                  <span key={d.doc_code} className="badge badge-info">
                    <FileText size={11} /> {d.doc_code}: {d.section_title}
                  </span>
                ))
              )}
            </div>

            <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)", borderTop: "1px solid var(--border)", paddingTop: 8 }}>
              <strong>Confidence &amp; Limitations:</strong> {sr.confidence_or_limitations}
            </div>

            {onFeedback && (
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", paddingTop: 6 }}>
                <input
                  type="text"
                  className="input"
                  style={{ flex: 1, minWidth: 180 }}
                  placeholder="Log field observation..."
                  value={observationValue ?? message.technician_observation ?? ""}
                  onChange={(e) => onObservationChange?.(e.target.value)}
                />
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => onFeedback("helpful")}>
                  <ThumbsUp size={13} /> Helpful
                </button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => onFeedback("incomplete")}>
                  Incomplete
                </button>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
