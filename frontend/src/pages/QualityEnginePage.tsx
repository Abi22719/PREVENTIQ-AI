import { FormEvent, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Play, ShieldCheck, SlidersHorizontal } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type {
  CleanedReading,
  QualityReport,
  QualityThreshold,
  SensorUpload,
} from "../types";

export function QualityEnginePage() {
  const { hasRole } = useAuth();
  const canEditThresholds = hasRole("Admin", "Facility Manager");

  const [uploads, setUploads] = useState<SensorUpload[]>([]);
  const [selectedUploadId, setSelectedUploadId] = useState<number>(0);
  const [reports, setReports] = useState<QualityReport[]>([]);
  const [activeReport, setActiveReport] = useState<QualityReport | null>(null);
  const [cleanedSeries, setCleanedSeries] = useState<CleanedReading[]>([]);
  const [selectedSensor, setSelectedSensor] = useState<string>("");
  const [thresholds, setThresholds] = useState<QualityThreshold[]>([]);
  const [editingThreshold, setEditingThreshold] = useState<QualityThreshold | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  const loadData = async () => {
    try {
      const [upData, repData, threshData] = await Promise.all([
        apiRequest<SensorUpload[]>("/ingestion/uploads"),
        apiRequest<QualityReport[]>("/quality/reports"),
        apiRequest<QualityThreshold[]>("/quality/thresholds"),
      ]);
      const imported = upData.filter((u) => u.status.startsWith("imported"));
      setUploads(imported);
      if (imported.length > 0 && selectedUploadId === 0) {
        setSelectedUploadId(imported[0].id);
      }
      setReports(repData);
      setThresholds(threshData);
      if (repData.length > 0 && !activeReport) {
        await selectReport(repData[0]);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load Sensor Trust Engine.");
    }
  };

  const selectReport = async (report: QualityReport) => {
    setActiveReport(report);
    const defaultSensor = report.sensor_scores[0]?.sensor_name || "";
    setSelectedSensor(defaultSensor);
    try {
      const cleaned = await apiRequest<CleanedReading[]>(`/quality/reports/${report.id}/cleaned?limit=300`);
      setCleanedSeries(cleaned);
    } catch {
      setCleanedSeries([]);
    }
  };

  useEffect(() => {
    void loadData();
  }, []);

  const handleRunAnalysis = async () => {
    if (!selectedUploadId) return;
    setError("");
    setNotice("");
    setBusy(true);
    try {
      const report = await apiRequest<QualityReport>(`/quality/analyze/${selectedUploadId}`, {
        method: "POST",
      });
      setNotice(`Quality report #${report.id} generated — Overall Score: ${report.overall_score}/100 (Grade ${report.trust_grade}).`);
      await loadData();
      await selectReport(report);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Quality analysis failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleSaveThreshold = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingThreshold) return;
    setError("");
    setNotice("");
    try {
      await apiRequest<QualityThreshold>("/quality/thresholds", {
        method: "PUT",
        body: JSON.stringify({
          equipment_id: editingThreshold.equipment_id,
          sensor_type: editingThreshold.sensor_type,
          expected_unit: editingThreshold.expected_unit,
          min_valid: editingThreshold.min_valid,
          max_valid: editingThreshold.max_valid,
          zscore_threshold: editingThreshold.zscore_threshold,
          iqr_multiplier: editingThreshold.iqr_multiplier,
          stuck_window_min_points: editingThreshold.stuck_window_min_points,
          stuck_tolerance: editingThreshold.stuck_tolerance,
          sudden_shift_sigma: editingThreshold.sudden_shift_sigma,
          drift_slope_threshold: editingThreshold.drift_slope_threshold,
          max_gap_seconds: editingThreshold.max_gap_seconds,
        }),
      });
      setNotice(`Threshold updated for ${editingThreshold.sensor_type}.`);
      setEditingThreshold(null);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save threshold.");
    }
  };

  const chartData = cleanedSeries
    .filter((r) => !selectedSensor || r.sensor_name === selectedSensor)
    .map((r) => ({
      time: new Date(r.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      original: r.original_value,
      cleaned: r.cleaned_value,
      flag: r.quality_flag,
    }));

  const dimensionBars = activeReport
    ? [
        { metric: "Completeness", score: activeReport.completeness_score },
        { metric: "Validity", score: activeReport.validity_score },
        { metric: "Consistency", score: activeReport.consistency_score },
        { metric: "Stability", score: activeReport.stability_score },
        { metric: "Timeliness", score: activeReport.timeliness_score },
      ]
    : [];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Sensor Trust &amp; Data Quality Engine</h1>
          <p className="page-subtitle">
            Detect missing gaps, outliers, stuck sensors, shifts, drift, and unit mismatches — preserving raw records while storing cleaned series separately.
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="card">
        <div className="grid grid-3" style={{ alignItems: "end" }}>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Select Imported Sensor Dataset</label>
            <select
              className="select"
              value={selectedUploadId}
              onChange={(e) => setSelectedUploadId(Number(e.target.value))}
            >
              {uploads.map((u) => (
                <option key={u.id} value={u.id}>
                  Upload #{u.id} — {u.original_filename} (Asset #{u.equipment_id})
                </option>
              ))}
            </select>
          </div>
          <div>
            <button
              className="btn btn-primary"
              disabled={!selectedUploadId || busy}
              onClick={handleRunAnalysis}
            >
              <Play size={16} />
              {busy ? "Analyzing..." : "Run Quality Analysis"}
            </button>
          </div>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Load Existing Report</label>
            <select
              className="select"
              value={activeReport?.id || ""}
              onChange={(e) => {
                const found = reports.find((r) => r.id === Number(e.target.value));
                if (found) void selectReport(found);
              }}
            >
              {reports.map((r) => (
                <option key={r.id} value={r.id}>
                  Report #{r.id} (Upload #{r.upload_id}) — {r.overall_score}/100 ({r.trust_grade})
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {activeReport && (
        <>
          <div className="grid grid-4" style={{ marginBottom: 18 }}>
            <div className="kpi-card">
              <div className="kpi-label">Overall Trust Score</div>
              <div className="kpi-value" style={{ color: activeReport.overall_score >= 80 ? "#059669" : "#d97706" }}>
                {activeReport.overall_score} / 100
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Trust Grade</div>
              <div className="kpi-value">
                <ShieldCheck size={20} style={{ verticalAlign: "middle", marginRight: 6 }} />
                Grade {activeReport.trust_grade}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Sensors Analyzed</div>
              <div className="kpi-value">{activeReport.sensor_scores.length}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Total Warnings</div>
              <div className="kpi-value">{activeReport.total_warnings}</div>
            </div>
          </div>

          <div className="grid grid-2">
            <div className="card">
              <h2 className="card-title">Transparent Quality Score Breakdown</h2>
              <div style={{ width: "100%", height: 260 }}>
                <ResponsiveContainer>
                  <BarChart data={dimensionBars}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="metric" />
                    <YAxis domain={[0, 100]} />
                    <Tooltip />
                    <Bar dataKey="score" fill="#0284c7" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <div className="flex-row" style={{ justifyContent: "space-between", marginBottom: 8 }}>
                <h2 className="card-title" style={{ margin: 0 }}>
                  Original vs Cleaned Sensor Telemetry
                </h2>
                <select
                  className="select"
                  style={{ width: 210 }}
                  value={selectedSensor}
                  onChange={(e) => setSelectedSensor(e.target.value)}
                >
                  {activeReport.sensor_scores.map((s) => (
                    <option key={s.sensor_name} value={s.sensor_name}>
                      {s.sensor_name} ({s.unit})
                    </option>
                  ))}
                </select>
              </div>
              <div style={{ width: "100%", height: 245 }}>
                <ResponsiveContainer>
                  <LineChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="time" />
                    <YAxis />
                    <Tooltip />
                    <Legend />
                    <Line type="monotone" dataKey="original" stroke="#94a3b8" strokeDasharray="4 4" dot={false} name="Original Raw" />
                    <Line type="monotone" dataKey="cleaned" stroke="#059669" strokeWidth={2} dot={false} name="Cleaned Series" />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="card">
            <h2 className="card-title">Per-Sensor Trust Metrics</h2>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Sensor</th>
                    <th>Type / Unit</th>
                    <th>Score</th>
                    <th>Missing %</th>
                    <th>Outlier %</th>
                    <th>Stuck Runs</th>
                    <th>Shifts</th>
                    <th>Drift</th>
                    <th>Range Violations</th>
                  </tr>
                </thead>
                <tbody>
                  {activeReport.sensor_scores.map((s) => (
                    <tr key={s.id}>
                      <td style={{ fontWeight: 600 }}>{s.sensor_name}</td>
                      <td>
                        {s.sensor_type} ({s.unit})
                      </td>
                      <td>
                        <span
                          className={`badge ${
                            s.quality_score >= 85
                              ? "badge-success"
                              : s.quality_score >= 65
                              ? "badge-warning"
                              : "badge-danger"
                          }`}
                        >
                          {s.quality_score}
                        </span>
                      </td>
                      <td>{(s.missing_rate * 100).toFixed(1)}%</td>
                      <td>{(s.outlier_rate * 100).toFixed(1)}%</td>
                      <td>{s.stuck_segments}</td>
                      <td>{s.shift_events}</td>
                      <td>{s.drift_detected ? "Yes" : "No"}</td>
                      <td>{s.range_violations}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card">
            <h2 className="card-title">Quality Warnings &amp; Diagnostic Context</h2>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Sensor</th>
                    <th>Type</th>
                    <th>Severity</th>
                    <th>Time Range</th>
                    <th>Reason</th>
                    <th>Diagnostic Interpretation</th>
                  </tr>
                </thead>
                <tbody>
                  {activeReport.warnings.map((w) => (
                    <tr key={w.id}>
                      <td style={{ fontWeight: 600 }}>{w.sensor_name}</td>
                      <td>{w.warning_type}</td>
                      <td>
                        <span
                          className={`badge ${
                            w.severity === "critical"
                              ? "badge-danger"
                              : w.severity === "warning"
                              ? "badge-warning"
                              : "badge-info"
                          }`}
                        >
                          {w.severity}
                        </span>
                      </td>
                      <td style={{ fontSize: "0.8rem" }}>
                        {w.start_time ? new Date(w.start_time).toLocaleString() : "—"}
                        {w.end_time ? ` → ${new Date(w.end_time).toLocaleString()}` : ""}
                      </td>
                      <td>{w.reason}</td>
                      <td style={{ fontSize: "0.82rem", color: "#475569" }}>
                        {w.diagnostic_note}
                      </td>
                    </tr>
                  ))}
                  {activeReport.warnings.length === 0 && (
                    <tr>
                      <td colSpan={6} style={{ color: "#059669" }}>
                        No quality warnings detected in this dataset.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}

      <div className="card">
        <div className="flex-row" style={{ justifyContent: "space-between", marginBottom: 10 }}>
          <h2 className="card-title" style={{ margin: 0 }}>
            <SlidersHorizontal size={16} style={{ verticalAlign: "middle", marginRight: 6 }} />
            Configurable Sensor-Type Thresholds
          </h2>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Sensor Type</th>
                <th>Expected Unit</th>
                <th>Valid Range</th>
                <th>Z-Score / IQR</th>
                <th>Stuck Min Pts</th>
                <th>Max Gap (s)</th>
                {canEditThresholds && <th>Action</th>}
              </tr>
            </thead>
            <tbody>
              {thresholds.map((t) => (
                <tr key={t.id}>
                  <td style={{ fontWeight: 600 }}>{t.sensor_type}</td>
                  <td>{t.expected_unit}</td>
                  <td>
                    [{t.min_valid}, {t.max_valid}]
                  </td>
                  <td>
                    {t.zscore_threshold} / {t.iqr_multiplier}
                  </td>
                  <td>{t.stuck_window_min_points}</td>
                  <td>{t.max_gap_seconds}</td>
                  {canEditThresholds && (
                    <td>
                      <button
                        className="btn btn-secondary btn-sm"
                        onClick={() => setEditingThreshold(t)}
                      >
                        Configure
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {editingThreshold && (
        <div className="modal-backdrop">
          <div className="modal-card">
            <h2 style={{ marginTop: 0 }}>
              Configure Threshold: {editingThreshold.sensor_type}
            </h2>
            <form onSubmit={handleSaveThreshold}>
              <div className="grid grid-2" style={{ gap: 10 }}>
                <div className="form-group">
                  <label className="form-label">Expected Unit</label>
                  <input
                    className="input"
                    value={editingThreshold.expected_unit}
                    onChange={(e) =>
                      setEditingThreshold({ ...editingThreshold, expected_unit: e.target.value })
                    }
                  />
                </div>
                <div className="form-group">
                  <label className="form-label">Max Gap (seconds)</label>
                  <input
                    type="number"
                    className="input"
                    value={editingThreshold.max_gap_seconds}
                    onChange={(e) =>
                      setEditingThreshold({
                        ...editingThreshold,
                        max_gap_seconds: Number(e.target.value),
                      })
                    }
                  />
                </div>
                <div className="form-group">
                  <label className="form-label">Min Valid</label>
                  <input
                    type="number"
                    step="any"
                    className="input"
                    value={editingThreshold.min_valid}
                    onChange={(e) =>
                      setEditingThreshold({
                        ...editingThreshold,
                        min_valid: Number(e.target.value),
                      })
                    }
                  />
                </div>
                <div className="form-group">
                  <label className="form-label">Max Valid</label>
                  <input
                    type="number"
                    step="any"
                    className="input"
                    value={editingThreshold.max_valid}
                    onChange={(e) =>
                      setEditingThreshold({
                        ...editingThreshold,
                        max_valid: Number(e.target.value),
                      })
                    }
                  />
                </div>
                <div className="form-group">
                  <label className="form-label">Modified Z-Score Threshold</label>
                  <input
                    type="number"
                    step="0.1"
                    className="input"
                    value={editingThreshold.zscore_threshold}
                    onChange={(e) =>
                      setEditingThreshold({
                        ...editingThreshold,
                        zscore_threshold: Number(e.target.value),
                      })
                    }
                  />
                </div>
                <div className="form-group">
                  <label className="form-label">Stuck Min Consecutive Points</label>
                  <input
                    type="number"
                    className="input"
                    value={editingThreshold.stuck_window_min_points}
                    onChange={(e) =>
                      setEditingThreshold({
                        ...editingThreshold,
                        stuck_window_min_points: Number(e.target.value),
                      })
                    }
                  />
                </div>
              </div>
              <div className="flex-row" style={{ justifyContent: "flex-end" }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setEditingThreshold(null)}
                >
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary">
                  Save Threshold
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
