import { FormEvent, useEffect, useState } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { TrendingUp } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import type { EquipmentListResponse, EquipmentSummary, SensorForecastRun } from "../types";

export function ForecastingPage() {
  const [equipmentList, setEquipmentList] = useState<EquipmentSummary[]>([]);
  const [selectedEquipmentId, setSelectedEquipmentId] = useState<number>(0);
  const [targetSensor, setTargetSensor] = useState("supply_air_temp_c");
  const [horizonSteps, setHorizonSteps] = useState(12);
  const [stepMinutes, setStepMinutes] = useState(15);
  const [forecasts, setForecasts] = useState<SensorForecastRun[]>([]);
  const [activeForecast, setActiveForecast] = useState<SensorForecastRun | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadData = async () => {
    try {
      const [eqRes, fcRes] = await Promise.all([
        apiRequest<EquipmentListResponse>("/equipment?page_size=50"),
        apiRequest<SensorForecastRun[]>("/forecasting/runs"),
      ]);
      setEquipmentList(eqRes.items);
      if (eqRes.items.length > 0 && selectedEquipmentId === 0) setSelectedEquipmentId(eqRes.items[0].id);
      setForecasts(fcRes);
      if (fcRes.length > 0 && !activeForecast) setActiveForecast(fcRes[0]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load forecasts.");
    }
  };

  useEffect(() => {
    void loadData();
  }, []);

  const handleGenerate = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedEquipmentId) return;
    setError("");
    setNotice("");
    try {
      const run = await apiRequest<SensorForecastRun>("/forecasting/run", {
        method: "POST",
        body: JSON.stringify({
          equipment_id: selectedEquipmentId,
          target_sensor: targetSensor,
          horizon_steps: horizonSteps,
          step_minutes: stepMinutes,
        }),
      });
      setActiveForecast(run);
      setNotice(`Forecast ${run.forecast_version} generated for '${run.target_sensor}'.`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Forecast generation failed.");
    }
  };

  const chartData =
    activeForecast?.forecast_points.map((pt) => ({
      time: new Date(pt.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      predicted: pt.predicted_value,
      band: [pt.lower_bound, pt.upper_bound],
      lower: pt.lower_bound,
      upper: pt.upper_bound,
      baseline: pt.baseline_mean,
    })) || [];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Failure Forecasting &amp; Uncertainty Engine</h1>
          <p className="page-subtitle">
            Sensor trend forecasting with quality-adjusted prediction intervals, baseline comparisons, and conditional RUL bounds only when supported by history.
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="card">
        <form onSubmit={handleGenerate} className="grid grid-4" style={{ alignItems: "end" }}>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Equipment</label>
            <select
              className="select"
              value={selectedEquipmentId}
              onChange={(e) => setSelectedEquipmentId(Number(e.target.value))}
            >
              {equipmentList.map((eq) => (
                <option key={eq.id} value={eq.id}>
                  {eq.asset_id} — {eq.name}
                </option>
              ))}
            </select>
          </div>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Target Sensor Column</label>
            <input
              className="input"
              required
              value={targetSensor}
              onChange={(e) => setTargetSensor(e.target.value)}
            />
          </div>
          <div className="grid grid-2" style={{ gap: 8 }}>
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label className="form-label">Steps</label>
              <input
                type="number"
                min={1}
                max={96}
                className="input"
                value={horizonSteps}
                onChange={(e) => setHorizonSteps(Number(e.target.value))}
              />
            </div>
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label className="form-label">Step (min)</label>
              <input
                type="number"
                min={1}
                max={1440}
                className="input"
                value={stepMinutes}
                onChange={(e) => setStepMinutes(Number(e.target.value))}
              />
            </div>
          </div>
          <div>
            <button type="submit" className="btn btn-primary">
              <TrendingUp size={16} /> Generate Forecast
            </button>
          </div>
        </form>
      </div>

      {activeForecast && (
        <>
          <div className="grid grid-4" style={{ marginBottom: 18 }}>
            <div className="kpi-card">
              <div className="kpi-label">Risk Trend</div>
              <div className="kpi-value" style={{ fontSize: "1.15rem" }}>
                <span
                  className={`badge ${
                    activeForecast.risk_trend === "stable"
                      ? "badge-success"
                      : activeForecast.risk_trend === "watch"
                      ? "badge-warning"
                      : "badge-danger"
                  }`}
                >
                  {activeForecast.risk_trend}
                </span>
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Current vs Baseline</div>
              <div className="kpi-value" style={{ fontSize: "1.2rem" }}>
                {activeForecast.current_value} / {activeForecast.baseline_mean}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Trend Slope (/hr)</div>
              <div className="kpi-value" style={{ fontSize: "1.2rem" }}>
                {activeForecast.degradation_slope_per_hour}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Conditional RUL</div>
              <div className="kpi-value" style={{ fontSize: "1.05rem" }}>
                {activeForecast.rul_supported && activeForecast.rul_confidence_interval
                  ? `${activeForecast.rul_confidence_interval.lower_hours}–${activeForecast.rul_confidence_interval.upper_hours}h`
                  : "Not Supported"}
              </div>
            </div>
          </div>

          <div className="card">
            <div className="flex-row" style={{ justifyContent: "space-between", marginBottom: 10 }}>
              <h2 className="card-title" style={{ margin: 0 }}>
                Forecast &amp; 95% Uncertainty Interval — {activeForecast.target_sensor} ({activeForecast.forecast_version})
              </h2>
              <select
                className="select"
                style={{ width: 260 }}
                value={activeForecast.id}
                onChange={(e) => {
                  const found = forecasts.find((f) => f.id === Number(e.target.value));
                  if (found) setActiveForecast(found);
                }}
              >
                {forecasts.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.forecast_version} — {f.target_sensor} ({f.risk_trend})
                  </option>
                ))}
              </select>
            </div>
            <div style={{ width: "100%", height: 280 }}>
              <ResponsiveContainer>
                <ComposedChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="time" />
                  <YAxis />
                  <Tooltip />
                  <ReferenceLine
                    y={activeForecast.baseline_mean}
                    stroke="#64748b"
                    strokeDasharray="4 4"
                    label="Baseline Mean"
                  />
                  <Area type="monotone" dataKey="upper" stroke="none" fill="#bae6fd" fillOpacity={0.45} name="Upper 95%" />
                  <Area type="monotone" dataKey="lower" stroke="none" fill="#ffffff" fillOpacity={1} name="Lower 95%" />
                  <Line type="monotone" dataKey="predicted" stroke="#0284c7" strokeWidth={2.5} name="Forecast" />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="grid grid-2">
            <div className="card">
              <h2 className="card-title">RUL &amp; History Limitations</h2>
              <div className="alert alert-warning">{activeForecast.rul_limitation_note}</div>
              <ul style={{ fontSize: "0.85rem", color: "#475569", paddingLeft: 18 }}>
                {activeForecast.limitations.map((lim, i) => (
                  <li key={i} style={{ marginBottom: 4 }}>
                    {lim}
                  </li>
                ))}
              </ul>
            </div>
            <div className="card">
              <h2 className="card-title">Holdout Backtest Evaluation</h2>
              {activeForecast.evaluation_metrics.evaluated ? (
                <div style={{ fontSize: "0.9rem" }}>
                  <p>
                    <strong>Backtest MAE:</strong> {String(activeForecast.evaluation_metrics.mae)}
                    <br />
                    <strong>Backtest RMSE:</strong> {String(activeForecast.evaluation_metrics.rmse)}
                    <br />
                    <strong>95% Interval Coverage:</strong>{" "}
                    {Number(activeForecast.evaluation_metrics.interval_coverage_95) * 100}%
                  </p>
                </div>
              ) : (
                <p style={{ color: "#64748b", fontSize: "0.88rem" }}>
                  {String(activeForecast.evaluation_metrics.reason || "Evaluation skipped.")}
                </p>
              )}
              <p style={{ fontSize: "0.84rem", color: "#64748b" }}>
                Data Quality Score at Run: {activeForecast.data_quality_score ?? "Unverified"}
              </p>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
