import { useEffect, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, BrainCircuit, Play } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import type {
  FaultDetectionRun,
  MLModelRegistryItem,
  SensorUpload,
} from "../types";

export function FaultDetectionPage() {
  const [uploads, setUploads] = useState<SensorUpload[]>([]);
  const [models, setModels] = useState<MLModelRegistryItem[]>([]);
  const [runs, setRuns] = useState<FaultDetectionRun[]>([]);
  const [selectedUploadId, setSelectedUploadId] = useState<number>(0);
  const [selectedAnomModelId, setSelectedAnomModelId] = useState<number>(0);
  const [selectedClfModelId, setSelectedClfModelId] = useState<number>(0);
  const [activeRun, setActiveRun] = useState<FaultDetectionRun | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  const loadAll = async () => {
    try {
      const [upData, modelData, runData] = await Promise.all([
        apiRequest<SensorUpload[]>("/ingestion/uploads"),
        apiRequest<MLModelRegistryItem[]>("/fault-detection/models"),
        apiRequest<FaultDetectionRun[]>("/fault-detection/runs"),
      ]);
      const imported = upData.filter((u) => u.status.startsWith("imported"));
      setUploads(imported);
      setModels(modelData);
      setRuns(runData);

      if (imported.length > 0 && selectedUploadId === 0) setSelectedUploadId(imported[0].id);
      const anomModels = modelData.filter((m) => m.task_type === "anomaly_detection");
      const clfModels = modelData.filter((m) => m.task_type === "fault_classification");
      if (anomModels.length > 0 && selectedAnomModelId === 0) setSelectedAnomModelId(anomModels[0].id);
      if (clfModels.length > 0 && selectedClfModelId === 0) setSelectedClfModelId(clfModels[0].id);
      if (runData.length > 0 && !activeRun) setActiveRun(runData[0]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load fault detection workspace.");
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  const handleRunDetection = async () => {
    if (!selectedUploadId) return;
    setError("");
    setNotice("");
    setBusy(true);
    try {
      const run = await apiRequest<FaultDetectionRun>("/fault-detection/run", {
        method: "POST",
        body: JSON.stringify({
          upload_id: selectedUploadId,
          anomaly_model_id: selectedAnomModelId || null,
          classifier_model_id: selectedClfModelId || null,
          use_cleaned_data: true,
        }),
      });
      setNotice(
        `Detection run #${run.id} completed: ${run.anomaly_count} anomaly record(s), ${run.fault_prediction_count} fault prediction(s).`
      );
      setActiveRun(run);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Fault detection failed.");
    } finally {
      setBusy(false);
    }
  };

  const chartData =
    activeRun?.anomalies.map((a) => ({
      time: new Date(a.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      anomaly_score: a.anomaly_score,
      condition: a.operating_condition,
    })) || [];

  const anomModels = models.filter((m) => m.task_type === "anomaly_detection");
  const clfModels = models.filter((m) => m.task_type === "fault_classification");

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Multi-Model HVAC Fault Detection</h1>
          <p className="page-subtitle">
            Run Isolation Forest anomaly scoring alongside XGBoost / Random Forest fault classification — separating statistical anomalies from confirmed diagnoses.
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="card">
        <div className="grid grid-4" style={{ alignItems: "end" }}>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Sensor Dataset</label>
            <select
              className="select"
              value={selectedUploadId}
              onChange={(e) => setSelectedUploadId(Number(e.target.value))}
            >
              {uploads.map((u) => (
                <option key={u.id} value={u.id}>
                  Upload #{u.id} — {u.original_filename}
                </option>
              ))}
            </select>
          </div>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Anomaly Model (Isolation Forest)</label>
            <select
              className="select"
              value={selectedAnomModelId}
              onChange={(e) => setSelectedAnomModelId(Number(e.target.value))}
            >
              {anomModels.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name} v{m.version}
                </option>
              ))}
            </select>
          </div>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Fault Classifier (XGBoost / RF)</label>
            <select
              className="select"
              value={selectedClfModelId}
              onChange={(e) => setSelectedClfModelId(Number(e.target.value))}
            >
              {clfModels.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name} v{m.version}
                </option>
              ))}
            </select>
          </div>
          <div>
            <button
              className="btn btn-primary"
              disabled={!selectedUploadId || busy}
              onClick={handleRunDetection}
            >
              <Play size={16} />
              {busy ? "Detecting..." : "Run Multi-Model Detection"}
            </button>
          </div>
        </div>
      </div>

      {activeRun && (
        <>
          <div className="alert alert-info">
            <AlertTriangle size={15} style={{ verticalAlign: "middle", marginRight: 6 }} />
            <strong>Diagnostic Distinction:</strong> Anomaly detection flags statistical deviations from normal operating profiles; classifier labels are probabilistic hypotheses. Neither constitutes a confirmed physical fault until verified via Module 07 / Module 10.
          </div>

          <div className="grid grid-4" style={{ marginBottom: 18 }}>
            <div className="kpi-card">
              <div className="kpi-label">Overall Condition</div>
              <div className="kpi-value" style={{ fontSize: "1.15rem" }}>
                <span
                  className={`badge ${
                    activeRun.overall_condition === "normal"
                      ? "badge-success"
                      : activeRun.overall_condition === "abnormal_anomaly_detected"
                      ? "badge-warning"
                      : "badge-danger"
                  }`}
                >
                  {activeRun.overall_condition}
                </span>
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Total Timestamps</div>
              <div className="kpi-value">{activeRun.total_samples}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Anomalies Detected</div>
              <div className="kpi-value" style={{ color: activeRun.anomaly_count > 0 ? "#d97706" : "#059669" }}>
                {activeRun.anomaly_count}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Fault Predictions</div>
              <div className="kpi-value" style={{ color: activeRun.fault_prediction_count > 0 ? "#dc2626" : "#059669" }}>
                {activeRun.fault_prediction_count}
              </div>
            </div>
          </div>

          <div className="card">
            <h2 className="card-title">Anomaly Score Timeline (0.0 Normal → 1.0 Anomalous)</h2>
            <div style={{ width: "100%", height: 240 }}>
              <ResponsiveContainer>
                <LineChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="time" />
                  <YAxis domain={[0, 1]} />
                  <Tooltip />
                  <ReferenceLine y={0.55} stroke="#dc2626" strokeDasharray="4 4" label="Anomaly Gate" />
                  <Line type="monotone" dataKey="anomaly_score" stroke="#0284c7" strokeWidth={2} name="Anomaly Score" />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="card table-wrap">
            <h2 className="card-title">Detected Anomalies &amp; Supporting Sensor Readings</h2>
            <table>
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>Condition</th>
                  <th>Anomaly Score</th>
                  <th>Classifier Prediction</th>
                  <th>Supporting Readings</th>
                  <th>Distinction Note</th>
                </tr>
              </thead>
              <tbody>
                {activeRun.anomalies
                  .filter((a) => a.is_anomaly || (a.classifier_prediction && a.classifier_prediction !== "normal"))
                  .slice(0, 30)
                  .map((a) => (
                    <tr key={a.id}>
                      <td style={{ whiteSpace: "nowrap" }}>{new Date(a.timestamp).toLocaleString()}</td>
                      <td>
                        <span className={`badge ${a.is_anomaly ? "badge-danger" : "badge-warning"}`}>
                          {a.operating_condition}
                        </span>
                      </td>
                      <td>{a.anomaly_score.toFixed(3)}</td>
                      <td>
                        {a.classifier_prediction || "—"} (
                        {a.classifier_confidence != null
                          ? `${(a.classifier_confidence * 100).toFixed(1)}%`
                          : "—"}
                        )
                      </td>
                      <td style={{ fontSize: "0.78rem" }}>
                        {Object.entries(a.supporting_readings)
                          .slice(0, 4)
                          .map(([k, v]) => `${k}: ${v}`)
                          .join(" | ")}
                      </td>
                      <td style={{ fontSize: "0.8rem", color: "#475569" }}>{a.distinction_note}</td>
                    </tr>
                  ))}
                {activeRun.anomalies.filter(
                  (a) => a.is_anomaly || (a.classifier_prediction && a.classifier_prediction !== "normal")
                ).length === 0 && (
                  <tr>
                    <td colSpan={6} style={{ color: "#059669" }}>
                      All samples operated within normal baseline boundaries.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </>
      )}

      <div className="card table-wrap">
        <div className="flex-row" style={{ justifyContent: "space-between", marginBottom: 10 }}>
          <h2 className="card-title" style={{ margin: 0 }}>
            <BrainCircuit size={16} style={{ verticalAlign: "middle", marginRight: 6 }} />
            Registered ML Models &amp; Evaluation Metrics
          </h2>
          {runs.length > 0 && (
            <select
              className="select"
              style={{ width: 260 }}
              value={activeRun?.id || ""}
              onChange={(e) => {
                const found = runs.find((r) => r.id === Number(e.target.value));
                if (found) setActiveRun(found);
              }}
            >
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  Run #{r.id} — {r.overall_condition} ({r.anomaly_count} anomalies)
                </option>
              ))}
            </select>
          )}
        </div>
        <table>
          <thead>
            <tr>
              <th>Model</th>
              <th>Type</th>
              <th>Task</th>
              <th>Category</th>
              <th>Evaluated?</th>
              <th>F1 / PR-AUC</th>
            </tr>
          </thead>
          <tbody>
            {models.map((m) => (
              <tr key={m.id}>
                <td style={{ fontWeight: 600 }}>
                  {m.name} <span className="badge badge-neutral">v{m.version}</span>
                </td>
                <td>{m.model_type}</td>
                <td>{m.task_type}</td>
                <td>{m.equipment_category}</td>
                <td>
                  {m.evaluation_metrics.evaluated_on_labeled_data ? (
                    <span className="badge badge-success">Measured Holdout</span>
                  ) : (
                    <span className="badge badge-warning">Unlabeled Fit</span>
                  )}
                </td>
                <td>
                  {m.evaluation_metrics.f1_weighted != null
                    ? `F1=${m.evaluation_metrics.f1_weighted} / PR-AUC=${m.evaluation_metrics.pr_auc_weighted ?? "N/A"}`
                    : String(m.evaluation_metrics.evaluation_note || "N/A")}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
