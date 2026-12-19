import { FormEvent, useEffect, useState } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CheckCircle2, Sliders } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type {
  CalibrationParameterVersion,
  EquipmentListResponse,
  EquipmentSummary,
  SensorUpload,
  SimulationValidationReport,
} from "../types";

export function CalibrationValidationPage() {
  const { hasRole } = useAuth();
  const canCalibrate = hasRole("Admin", "Facility Manager");

  const [equipmentList, setEquipmentList] = useState<EquipmentSummary[]>([]);
  const [uploads, setUploads] = useState<SensorUpload[]>([]);
  const [calVersions, setCalVersions] = useState<CalibrationParameterVersion[]>([]);
  const [reports, setReports] = useState<SimulationValidationReport[]>([]);

  const [selectedEqId, setSelectedEqId] = useState<number>(0);
  const [calUploadId, setCalUploadId] = useState<number>(0);
  const [valUploadId, setValUploadId] = useState<number>(0);
  const [selectedCalId, setSelectedCalId] = useState<number>(0);
  const [targetSensor, setTargetSensor] = useState("ahu_power_kw");
  const [activeReport, setActiveReport] = useState<SimulationValidationReport | null>(null);

  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadAll = async () => {
    try {
      const [eqRes, upRes, calRes, repRes] = await Promise.all([
        apiRequest<EquipmentListResponse>("/equipment?page_size=50"),
        apiRequest<SensorUpload[]>("/ingestion/uploads"),
        apiRequest<CalibrationParameterVersion[]>("/calibration/versions"),
        apiRequest<SimulationValidationReport[]>("/calibration/reports"),
      ]);
      const imported = upRes.filter((u) => u.status.startsWith("imported"));
      setEquipmentList(eqRes.items);
      setUploads(imported);
      setCalVersions(calRes);
      setReports(repRes);

      if (eqRes.items.length > 0 && selectedEqId === 0) setSelectedEqId(eqRes.items[0].id);
      if (imported.length > 0 && calUploadId === 0) setCalUploadId(imported[0].id);
      if (imported.length > 1 && valUploadId === 0) setValUploadId(imported[1].id);
      else if (imported.length === 1 && valUploadId === 0) setValUploadId(imported[0].id);
      if (calRes.length > 0 && selectedCalId === 0) setSelectedCalId(calRes[0].id);
      if (repRes.length > 0 && !activeReport) setActiveReport(repRes[0]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load calibration & validation.");
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  const handleCalibrate = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedEqId || !calUploadId) return;
    setError("");
    setNotice("");
    try {
      const cal = await apiRequest<CalibrationParameterVersion>("/calibration/calibrate", {
        method: "POST",
        body: JSON.stringify({
          equipment_id: selectedEqId,
          calibration_upload_id: calUploadId,
          target_sensor: targetSensor,
        }),
      });
      setSelectedCalId(cal.id);
      setNotice(`Calibration parameter version ${cal.version_tag} saved.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Calibration failed.");
    }
  };

  const handleValidate = async () => {
    if (!selectedEqId || !valUploadId) return;
    setError("");
    setNotice("");
    try {
      const rep = await apiRequest<SimulationValidationReport>("/calibration/validate", {
        method: "POST",
        body: JSON.stringify({
          equipment_id: selectedEqId,
          validation_upload_id: valUploadId,
          target_sensor: targetSensor,
          calibration_version_id: selectedCalId || null,
        }),
      });
      setActiveReport(rep);
      setNotice(`Independent validation report #${rep.id} generated (${rep.validation_status}).`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Validation failed.");
    }
  };

  const chartData =
    activeReport?.comparison_series.map((pt) => ({
      time: new Date(pt.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      measured: pt.measured,
      simulated: pt.simulated,
    })) || [];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Simulation Calibration &amp; Validation</h1>
          <p className="page-subtitle">
            Calibrate simulation parameters on historical data and validate independently on separate datasets (MAE, RMSE, MAPE).
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="grid grid-2">
        {canCalibrate && (
          <div className="card">
            <h2 className="card-title">1. Calibrate on Historical Dataset</h2>
            <form onSubmit={handleCalibrate}>
              <div className="form-group">
                <label className="form-label">Equipment</label>
                <select
                  className="select"
                  value={selectedEqId}
                  onChange={(e) => setSelectedEqId(Number(e.target.value))}
                >
                  {equipmentList.map((eq) => (
                    <option key={eq.id} value={eq.id}>
                      {eq.asset_id} — {eq.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">Calibration Upload</label>
                <select
                  className="select"
                  value={calUploadId}
                  onChange={(e) => setCalUploadId(Number(e.target.value))}
                >
                  {uploads.map((u) => (
                    <option key={u.id} value={u.id}>
                      Upload #{u.id} — {u.original_filename}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">Target Sensor</label>
                <input
                  className="input"
                  required
                  value={targetSensor}
                  onChange={(e) => setTargetSensor(e.target.value)}
                />
              </div>
              <button type="submit" className="btn btn-secondary">
                <Sliders size={15} /> Fit Calibration Version
              </button>
            </form>
          </div>
        )}

        <div className="card">
          <h2 className="card-title">2. Independent Validation (Separate Dataset Required)</h2>
          <div className="form-group">
            <label className="form-label">Calibration Parameter Version</label>
            <select
              className="select"
              value={selectedCalId}
              onChange={(e) => setSelectedCalId(Number(e.target.value))}
            >
              <option value={0}>Uncalibrated Baseline (No Calibration)</option>
              {calVersions.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.version_tag} — {c.target_sensor} (Calibrated on Upload #{c.calibration_upload_id})
                </option>
              ))}
            </select>
          </div>
          <div className="form-group">
            <label className="form-label">Validation Upload (Must Differ from Calibration Upload)</label>
            <select
              className="select"
              value={valUploadId}
              onChange={(e) => setValUploadId(Number(e.target.value))}
            >
              {uploads.map((u) => (
                <option key={u.id} value={u.id}>
                  Upload #{u.id} — {u.original_filename}
                </option>
              ))}
            </select>
          </div>
          <button className="btn btn-primary" disabled={!selectedEqId || !valUploadId} onClick={handleValidate}>
            <CheckCircle2 size={15} /> Run Independent Validation
          </button>
        </div>
      </div>

      {activeReport && (
        <>
          <div className="alert alert-info">{activeReport.validation_disclaimer}</div>

          <div className="grid grid-4" style={{ marginBottom: 18 }}>
            <div className="kpi-card">
              <div className="kpi-label">Validation Status</div>
              <div className="kpi-value" style={{ fontSize: "1.1rem" }}>
                <span
                  className={`badge ${
                    activeReport.validation_status === "acceptable"
                      ? "badge-success"
                      : activeReport.validation_status === "poor_performance"
                      ? "badge-danger"
                      : "badge-warning"
                  }`}
                >
                  {activeReport.validation_status}
                </span>
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">MAE</div>
              <div className="kpi-value">{activeReport.mae}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">RMSE</div>
              <div className="kpi-value">{activeReport.rmse}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">MAPE (%)</div>
              <div className="kpi-value">
                {activeReport.mape_pct != null ? `${activeReport.mape_pct}%` : "N/A"}
              </div>
            </div>
          </div>

          <div className="card">
            <div className="flex-row" style={{ justifyContent: "space-between", marginBottom: 8 }}>
              <h2 className="card-title" style={{ margin: 0 }}>
                Measured vs Simulated Comparison — {activeReport.target_sensor}
              </h2>
              {reports.length > 0 && (
                <select
                  className="select"
                  style={{ width: 250 }}
                  value={activeReport.id}
                  onChange={(e) => {
                    const found = reports.find((r) => r.id === Number(e.target.value));
                    if (found) setActiveReport(found);
                  }}
                >
                  {reports.map((r) => (
                    <option key={r.id} value={r.id}>
                      Report #{r.id} ({r.validation_status})
                    </option>
                  ))}
                </select>
              )}
            </div>
            <div style={{ fontSize: "0.82rem", color: "#64748b", marginBottom: 10 }}>
              Validation Period:{" "}
              {activeReport.validation_time_start
                ? new Date(activeReport.validation_time_start).toLocaleString()
                : "—"}{" "}
              →{" "}
              {activeReport.validation_time_end
                ? new Date(activeReport.validation_time_end).toLocaleString()
                : "—"}{" "}
              • Samples: {activeReport.sample_count}
            </div>
            <div style={{ width: "100%", height: 260 }}>
              <ResponsiveContainer>
                <LineChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="time" />
                  <YAxis />
                  <Tooltip />
                  <Legend />
                  <Line type="monotone" dataKey="measured" stroke="#059669" strokeWidth={2} name="Measured" />
                  <Line type="monotone" dataKey="simulated" stroke="#0284c7" strokeDasharray="5 4" strokeWidth={2} name="Simulated" />
                </LineChart>
              </ResponsiveContainer>
            </div>

            {activeReport.uncertainty_and_limitations.length > 0 && (
              <div className="alert alert-warning" style={{ marginTop: 12 }}>
                <strong>Uncertainty &amp; Limitations:</strong>
                <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
                  {activeReport.uncertainty_and_limitations.map((l, i) => (
                    <li key={i}>{l}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
