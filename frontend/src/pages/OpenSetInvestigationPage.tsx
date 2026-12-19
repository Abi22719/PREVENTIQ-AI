import { FormEvent, useEffect, useState } from "react";
import { CheckCircle, HelpCircle, Play } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import type { FaultDetectionRun, FaultInvestigationCase } from "../types";

const FAULT_CATEGORIES = [
  "filter_restriction",
  "fan_degradation",
  "stuck_damper",
  "valve_malfunction",
  "coil_performance_issue",
  "sensor_malfunction",
  "unknown_pattern_new_fault",
  "false_alarm_normal_operation",
];

export function OpenSetInvestigationPage() {
  const [runs, setRuns] = useState<FaultDetectionRun[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<number>(0);
  const [cases, setCases] = useState<FaultInvestigationCase[]>([]);
  const [unknownOnly, setUnknownOnly] = useState(false);
  const [confThreshold, setConfThreshold] = useState(0.55);
  const [activeCase, setActiveCase] = useState<FaultInvestigationCase | null>(null);
  const [confirmFault, setConfirmFault] = useState("filter_restriction");
  const [confirmNotes, setConfirmNotes] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadData = async () => {
    try {
      const [runList, caseList] = await Promise.all([
        apiRequest<FaultDetectionRun[]>("/fault-detection/runs"),
        apiRequest<FaultInvestigationCase[]>(
          `/classification/cases${unknownOnly ? "?unknown_only=true" : ""}`
        ),
      ]);
      setRuns(runList);
      setCases(caseList);
      if (runList.length > 0 && selectedRunId === 0) setSelectedRunId(runList[0].id);
      if (caseList.length > 0 && !activeCase) setActiveCase(caseList[0]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load fault classification cases.");
    }
  };

  useEffect(() => {
    void loadData();
  }, [unknownOnly]);

  const handleInvestigate = async () => {
    if (!selectedRunId) return;
    setError("");
    setNotice("");
    try {
      const created = await apiRequest<FaultInvestigationCase[]>("/classification/investigate", {
        method: "POST",
        body: JSON.stringify({
          detection_run_id: selectedRunId,
          confidence_threshold: confThreshold,
          distance_multiplier: 1.45,
        }),
      });
      setNotice(`Generated ${created.length} fault investigation case(s).`);
      if (created.length > 0) setActiveCase(created[0]);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Investigation failed.");
    }
  };

  const handleConfirmFault = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeCase) return;
    setError("");
    setNotice("");
    try {
      const updated = await apiRequest<FaultInvestigationCase>(
        `/classification/cases/${activeCase.id}/confirm`,
        {
          method: "POST",
          body: JSON.stringify({
            technician_confirmed_fault: confirmFault,
            investigation_status:
              confirmFault === "unknown_pattern_new_fault"
                ? "unknown_archived"
                : confirmFault === "false_alarm_normal_operation"
                ? "dismissed"
                : "confirmed",
            technician_notes: confirmNotes || undefined,
          }),
        }
      );
      setActiveCase(updated);
      setNotice(`Case #${updated.id} updated with technician ground-truth confirmation.`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Confirmation failed.");
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Fault Classification &amp; Open-Set Investigation</h1>
          <p className="page-subtitle">
            Classify known HVAC fault patterns, flag unfamiliar patterns as requiring investigation, and record technician-confirmed ground truth separately.
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="card">
        <div className="grid grid-4" style={{ alignItems: "end" }}>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Fault Detection Run (Module 06)</label>
            <select
              className="select"
              value={selectedRunId}
              onChange={(e) => setSelectedRunId(Number(e.target.value))}
            >
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  Run #{r.id} — {r.overall_condition} ({r.anomaly_count} anomalies)
                </option>
              ))}
            </select>
          </div>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Open-Set Confidence Gate</label>
            <input
              type="number"
              step="0.05"
              min="0.2"
              max="0.95"
              className="input"
              value={confThreshold}
              onChange={(e) => setConfThreshold(Number(e.target.value))}
            />
          </div>
          <div>
            <button className="btn btn-primary" disabled={!selectedRunId} onClick={handleInvestigate}>
              <Play size={16} /> Classify &amp; Open-Set Check
            </button>
          </div>
          <label className="flex-row" style={{ fontSize: "0.88rem", cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={unknownOnly}
              onChange={(e) => setUnknownOnly(e.target.checked)}
            />
            Unknown-Pattern Archive Only
          </label>
        </div>
      </div>

      <div className="grid grid-2">
        <div className="card table-wrap">
          <h2 className="card-title">Investigation Queue ({cases.length})</h2>
          <table>
            <thead>
              <tr>
                <th>Case</th>
                <th>Model Prediction</th>
                <th>Confidence</th>
                <th>Technician Confirmed</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {cases.map((c) => (
                <tr
                  key={c.id}
                  onClick={() => setActiveCase(c)}
                  style={{
                    cursor: "pointer",
                    background: activeCase?.id === c.id ? "#f0f9ff" : undefined,
                  }}
                >
                  <td>#{c.id}</td>
                  <td>
                    {c.is_open_set_unknown ? (
                      <span className="badge badge-warning">
                        <HelpCircle size={12} style={{ marginRight: 4 }} />
                        {c.predicted_fault_category}
                      </span>
                    ) : (
                      <span className="badge badge-info">{c.predicted_fault_category}</span>
                    )}
                  </td>
                  <td>{(c.confidence_score * 100).toFixed(1)}%</td>
                  <td>{c.technician_confirmed_fault || "Pending"}</td>
                  <td>
                    <span className="badge badge-neutral">{c.investigation_status}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {activeCase && (
          <div className="card">
            <h2 className="card-title">
              Case #{activeCase.id} — Model Prediction vs Technician Confirmation
            </h2>
            <p style={{ fontSize: "0.88rem" }}>
              <strong>Model Prediction:</strong>{" "}
              <span className={`badge ${activeCase.is_open_set_unknown ? "badge-warning" : "badge-info"}`}>
                {activeCase.predicted_fault_category}
              </span>{" "}
              ({(activeCase.confidence_score * 100).toFixed(1)}% confidence
              {activeCase.distance_to_known_centroid != null
                ? `, centroid distance ${activeCase.distance_to_known_centroid}`
                : ""}
              )
            </p>
            {activeCase.open_set_reason && (
              <div className="alert alert-warning">
                <strong>Open-Set Flag Reason:</strong> {activeCase.open_set_reason}
              </div>
            )}

            <div style={{ marginBottom: 12 }}>
              <strong style={{ fontSize: "0.86rem" }}>Supporting Sensor Evidence (z-deviations):</strong>
              <ul style={{ margin: "6px 0", paddingLeft: 18, fontSize: "0.84rem" }}>
                {activeCase.supporting_evidence.map((ev, i) => (
                  <li key={i}>
                    <code>{String(ev.sensor_feature)}</code>: {String(ev.observed_value)} ({String(ev.direction)}, z={String(ev.z_deviation)})
                  </li>
                ))}
              </ul>
            </div>

            <div className="alert alert-info" style={{ fontSize: "0.8rem" }}>
              <strong>Model Limitations:</strong>
              <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
                {activeCase.model_limitations.map((lim, i) => (
                  <li key={i}>{lim}</li>
                ))}
              </ul>
            </div>

            <form onSubmit={handleConfirmFault} style={{ marginTop: 14, paddingTop: 12, borderTop: "1px solid #e2e8f0" }}>
              <div style={{ fontWeight: 600, marginBottom: 8 }}>
                <CheckCircle size={15} style={{ verticalAlign: "middle", marginRight: 5 }} />
                Record Technician-Confirmed Fault (Ground Truth)
              </div>
              <div className="form-group">
                <label className="form-label">Confirmed Fault Category</label>
                <select
                  className="select"
                  value={confirmFault}
                  onChange={(e) => setConfirmFault(e.target.value)}
                >
                  {FAULT_CATEGORIES.map((cat) => (
                    <option key={cat} value={cat}>
                      {cat}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">Inspection Notes</label>
                <textarea
                  className="textarea"
                  rows={2}
                  value={confirmNotes}
                  onChange={(e) => setConfirmNotes(e.target.value)}
                  placeholder="Observed differential pressure across filter bank..."
                />
              </div>
              <button type="submit" className="btn btn-primary btn-sm">
                Save Confirmed Ground Truth
              </button>
            </form>
          </div>
        )}
      </div>
    </div>
  );
}
