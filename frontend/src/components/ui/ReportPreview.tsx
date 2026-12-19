import { Printer } from "lucide-react";
import type { FailureInvestigationReport } from "../../types";
import { StatusBadge } from "./StatusBadge";

export function ReportPreview({ report }: { report: FailureInvestigationReport }) {
  return (
    <div className="card" style={{ marginBottom: 0 }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-start",
          borderBottom: "1px solid var(--border)",
          paddingBottom: 14,
          marginBottom: 14,
          gap: 12,
          flexWrap: "wrap",
        }}
      >
        <div>
          <div className="mono" style={{ fontSize: "0.75rem", color: "var(--accent)", fontWeight: 600 }}>
            INVESTIGATION REPORT #{report.id} · {report.asset_id}
          </div>
          <h3 style={{ margin: "4px 0 0", fontSize: "1.08rem" }}>{report.equipment_name}</h3>
          <div style={{ fontSize: "0.84rem", color: "var(--text-secondary)", marginTop: 2 }}>
            {report.detected_abnormality}
          </div>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <StatusBadge status={report.status} />
          <StatusBadge
            status={report.investigation_confidence_label}
            tone="info"
            label={`Confidence: ${report.investigation_confidence_label} (${Math.round(report.investigation_confidence_score * 100)}%)`}
          />
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => window.print()}
          >
            <Printer size={14} /> Print Report
          </button>
        </div>
      </div>

      <div className="alert alert-warning" style={{ marginBottom: 14 }}>
        <strong>Reliability &amp; Evidence Policy:</strong> {report.hypothesis_disclaimer}
      </div>

      <div className="grid-2" style={{ gap: 14 }}>
        <div>
          <div style={{ fontWeight: 600, fontSize: "0.82rem", color: "var(--text-secondary)", marginBottom: 6 }}>
            Recommended Inspection Activities
          </div>
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: "0.85rem" }}>
            {report.recommended_inspections.map((step, i) => (
              <li key={i} style={{ marginBottom: 5 }}>{step}</li>
            ))}
          </ul>
        </div>
        <div>
          <div style={{ fontWeight: 600, fontSize: "0.82rem", color: "var(--text-secondary)", marginBottom: 6 }}>
            Suggested Next Actions
          </div>
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: "0.85rem" }}>
            {report.suggested_next_actions.map((act, i) => (
              <li key={i} style={{ marginBottom: 5 }}>{act}</li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
