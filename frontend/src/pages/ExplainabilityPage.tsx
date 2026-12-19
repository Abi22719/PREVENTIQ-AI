import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Eye, ShieldAlert } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import type { ExplainabilityReport, FaultDetectionRun } from "../types";

export function ExplainabilityPage() {
  const [runs, setRuns] = useState<FaultDetectionRun[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<number>(0);
  const [reports, setReports] = useState<ExplainabilityReport[]>([]);
  const [activeReport, setActiveReport] = useState<ExplainabilityReport | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadData = async () => {
    try {
      const [runList, repList] = await Promise.all([
        apiRequest<FaultDetectionRun[]>("/fault-detection/runs"),
        apiRequest<ExplainabilityReport[]>("/explainability/reports"),
      ]);
      setRuns(runList);
      setReports(repList);
      if (runList.length > 0 && selectedRunId === 0) setSelectedRunId(runList[0].id);
      if (repList.length > 0 && !activeReport) setActiveReport(repList[0]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load explainability reports.");
    }
  };

  useEffect(() => {
    void loadData();
  }, []);

  const handleGenerate = async () => {
    if (!selectedRunId) return;
    setError("");
    setNotice("");
    try {
      const rep = await apiRequest<ExplainabilityReport>("/explainability/generate", {
        method: "POST",
        body: JSON.stringify({ detection_run_id: selectedRunId }),
      });
      setActiveReport(rep);
      setNotice(`Explainability report #${rep.id} generated using SHAP.`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to generate SHAP report.");
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Model Explainability &amp; Reliability</h1>
          <p className="page-subtitle">
            Inspect global &amp; local SHAP attributions, holdout evaluation metrics, model disagreement, and separate confidence vs data quality vs performance.
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="card">
        <div className="grid grid-3" style={{ alignItems: "end" }}>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Detection Run to Explain</label>
            <select
              className="select"
              value={selectedRunId}
              onChange={(e) => setSelectedRunId(Number(e.target.value))}
            >
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  Run #{r.id} — {r.overall_condition} ({r.total_samples} samples)
                </option>
              ))}
            </select>
          </div>
          <div>
            <button className="btn btn-primary" disabled={!selectedRunId} onClick={handleGenerate}>
              <Eye size={16} /> Generate SHAP Report
            </button>
          </div>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Saved Report</label>
            <select
              className="select"
              value={activeReport?.id || ""}
              onChange={(e) => {
                const found = reports.find((r) => r.id === Number(e.target.value));
                if (found) setActiveReport(found);
              }}
            >
              {reports.map((r) => (
                <option key={r.id} value={r.id}>
                  Report #{r.id} (v{r.model_version})
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {activeReport && (
        <>
          <div className="alert alert-info">{activeReport.non_causal_disclaimer}</div>

          {activeReport.model_disagreement_detected && (
            <div className="alert alert-warning">
              <ShieldAlert size={15} style={{ verticalAlign: "middle", marginRight: 6 }} />
              <strong>Model Disagreement Flagged:</strong> {activeReport.disagreement_details.count} sample(s) showed conflicting predictions across ensemble models.
            </div>
          )}

          <div className="grid grid-4" style={{ marginBottom: 18 }}>
            <div className="kpi-card">
              <div className="kpi-label">Model Confidence (Avg)</div>
              <div className="kpi-value">
                {(activeReport.reliability_panel.model_confidence_avg * 100).toFixed(1)}%
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Data Quality (Module 04)</div>
              <div className="kpi-value">
                {activeReport.reliability_panel.data_quality_score ?? "N/A"} (
                {activeReport.reliability_panel.data_trust_grade})
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Measured Holdout F1</div>
              <div className="kpi-value">
                {String(activeReport.evaluation_metrics.f1_weighted ?? "Unlabeled")}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Feature Coverage</div>
              <div className="kpi-value">
                {(activeReport.reliability_panel.feature_coverage_ratio * 100).toFixed(0)}%
              </div>
            </div>
          </div>

          <div className="grid grid-2">
            <div className="card">
              <h2 className="card-title">Global SHAP Feature Attribution</h2>
              <div style={{ width: "100%", height: 260 }}>
                <ResponsiveContainer>
                  <BarChart
                    data={activeReport.global_feature_importance}
                    layout="vertical"
                    margin={{ left: 30 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis type="number" />
                    <YAxis type="category" dataKey="feature" width={120} />
                    <Tooltip />
                    <Bar dataKey="mean_abs_shap" fill="#0284c7" name="Mean |SHAP|" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <h2 className="card-title">Reliability Panel &amp; Technician Feedback Tracking</h2>
              <p style={{ fontSize: "0.85rem", color: "#475569" }}>
                <strong>Model Version:</strong> v{activeReport.model_version}
                <br />
                <strong>Training Date:</strong> {new Date(activeReport.training_date).toLocaleDateString()}
                <br />
                <strong>Dataset:</strong> {activeReport.dataset_description}
                <br />
                <strong>Precision / Recall / PR-AUC:</strong>{" "}
                {String(activeReport.evaluation_metrics.precision_weighted ?? "N/A")} /{" "}
                {String(activeReport.evaluation_metrics.recall_weighted ?? "N/A")} /{" "}
                {String(activeReport.evaluation_metrics.pr_auc_weighted ?? "N/A")}
              </p>
              <div style={{ fontSize: "0.85rem", marginBottom: 10 }}>
                <strong>Verified Label Tracking:</strong>{" "}
                {activeReport.feedback_tracking.verified_label_count || 0} confirmed •{" "}
                {activeReport.feedback_tracking.false_alarms || 0} false alarms •{" "}
                {activeReport.feedback_tracking.missed_detections || 0} missed detections
              </div>
              <ul style={{ fontSize: "0.82rem", color: "#475569", paddingLeft: 18 }}>
                {activeReport.reliability_panel.limitations.map((l, idx) => (
                  <li key={idx}>{l}</li>
                ))}
              </ul>
            </div>
          </div>

          <div className="card table-wrap">
            <h2 className="card-title">Local Per-Timestamp SHAP Explanations</h2>
            <table>
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>Predicted Label</th>
                  <th>Confidence</th>
                  <th>Top Contributing Features (SHAP)</th>
                </tr>
              </thead>
              <tbody>
                {activeReport.local_explanations.map((loc, idx) => (
                  <tr key={idx}>
                    <td>{new Date(loc.timestamp).toLocaleString()}</td>
                    <td>
                      <span className="badge badge-info">{loc.predicted_label}</span>
                    </td>
                    <td>{(loc.model_confidence * 100).toFixed(1)}%</td>
                    <td style={{ fontSize: "0.8rem" }}>
                      {loc.top_contributions
                        .slice(0, 4)
                        .map((c) => `${c.feature}=${c.feature_value} (${c.shap_value >= 0 ? "+" : ""}${c.shap_value})`)
                        .join(" | ")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
