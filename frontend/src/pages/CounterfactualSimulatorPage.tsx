import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Play } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import type {
  CounterfactualScenarioRun,
  EquipmentListResponse,
  EquipmentSummary,
} from "../types";

export function CounterfactualSimulatorPage() {
  const [equipmentList, setEquipmentList] = useState<EquipmentSummary[]>([]);
  const [selectedEqId, setSelectedEqId] = useState<number>(0);
  const [horizonDays, setHorizonDays] = useState(30);
  const [rate, setRate] = useState(0.14);
  const [scenarios, setScenarios] = useState<CounterfactualScenarioRun[]>([]);
  const [compared, setCompared] = useState<CounterfactualScenarioRun[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadData = async () => {
    try {
      const [eqRes, scRes] = await Promise.all([
        apiRequest<EquipmentListResponse>("/equipment?page_size=50"),
        apiRequest<CounterfactualScenarioRun[]>("/simulator/scenarios"),
      ]);
      setEquipmentList(eqRes.items);
      if (eqRes.items.length > 0 && selectedEqId === 0) setSelectedEqId(eqRes.items[0].id);
      setScenarios(scRes);
      if (scRes.length > 0 && compared.length === 0) setCompared(scRes.slice(0, 5));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load simulator.");
    }
  };

  useEffect(() => {
    void loadData();
  }, []);

  const handleCompareAll = async () => {
    if (!selectedEqId) return;
    setError("");
    setNotice("");
    try {
      const res = await apiRequest<CounterfactualScenarioRun[]>("/simulator/compare", {
        method: "POST",
        body: JSON.stringify({
          equipment_id: selectedEqId,
          horizon_days: horizonDays,
          electricity_rate_per_kwh: rate,
          monte_carlo_iterations: 300,
        }),
      });
      setCompared(res);
      setNotice(`Simulated & compared ${res.length} counterfactual HVAC scenarios.`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Comparison failed.");
    }
  };

  const chartData = compared.map((s) => ({
    name: s.scenario_type.replace(/_/g, " "),
    median_cost: s.estimated_outcomes.simulated_total_cost_usd.p50_median,
    p90_cost: s.estimated_outcomes.simulated_total_cost_usd.p90,
    median_risk: s.estimated_outcomes.relative_risk_indicator.p50_median,
  }));

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Counterfactual &amp; Consequence Simulator</h1>
          <p className="page-subtitle">
            Compare operating &amp; maintenance scenarios with Monte Carlo uncertainty ranges and sensitivity analysis — clearly labeled as simulated estimates.
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="card">
        <div className="grid grid-4" style={{ alignItems: "end" }}>
          <div className="form-group" style={{ marginBottom: 0 }}>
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
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Horizon (Days)</label>
            <input
              type="number"
              min={1}
              max={365}
              className="input"
              value={horizonDays}
              onChange={(e) => setHorizonDays(Number(e.target.value))}
            />
          </div>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Electricity Rate ($/kWh)</label>
            <input
              type="number"
              step="0.01"
              className="input"
              value={rate}
              onChange={(e) => setRate(Number(e.target.value))}
            />
          </div>
          <div>
            <button className="btn btn-primary" disabled={!selectedEqId} onClick={handleCompareAll}>
              <Play size={16} /> Simulate &amp; Compare Scenarios
            </button>
          </div>
        </div>
      </div>

      {compared.length > 0 && (
        <>
          <div className="alert alert-warning">{compared[0].simulation_disclaimer}</div>

          <div className="card">
            <h2 className="card-title">Simulated Total Cost Comparison (Median vs P90 Uncertainty, USD)</h2>
            <div style={{ width: "100%", height: 260 }}>
              <ResponsiveContainer>
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="name" />
                  <YAxis />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="median_cost" fill="#0284c7" name="Simulated Median Cost ($)" />
                  <Bar dataKey="p90_cost" fill="#94a3b8" name="Simulated P90 Cost ($)" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="card table-wrap">
            <h2 className="card-title">Scenario Outcomes &amp; Monte Carlo Ranges (All Values Simulated)</h2>
            <table>
              <thead>
                <tr>
                  <th>Scenario</th>
                  <th>Simulated?</th>
                  <th>Energy Range [P10–P90] kWh</th>
                  <th>Total Cost Median [P10–P90]</th>
                  <th>Downtime [P10–P90] hrs</th>
                  <th>Risk Index</th>
                </tr>
              </thead>
              <tbody>
                {compared.map((s) => (
                  <tr key={s.id}>
                    <td style={{ fontWeight: 600 }}>{s.scenario_name}</td>
                    <td>
                      <span className="badge badge-warning">SIMULATED</span>
                    </td>
                    <td>
                      {s.estimated_outcomes.simulated_energy_kwh.p10} –{" "}
                      {s.estimated_outcomes.simulated_energy_kwh.p90}
                    </td>
                    <td>
                      ${s.estimated_outcomes.simulated_total_cost_usd.p50_median} [$
                      {s.estimated_outcomes.simulated_total_cost_usd.p10}–$
                      {s.estimated_outcomes.simulated_total_cost_usd.p90}]
                    </td>
                    <td>
                      {s.estimated_outcomes.downtime_hours_range.p10} –{" "}
                      {s.estimated_outcomes.downtime_hours_range.p90}h
                    </td>
                    <td>{s.estimated_outcomes.relative_risk_indicator.p50_median} / 100</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="card table-wrap">
            <h2 className="card-title">
              Sensitivity Analysis (±20% Perturbations on {compared[0].scenario_name})
            </h2>
            <table>
              <thead>
                <tr>
                  <th>Parameter</th>
                  <th>Low (-20%) Cost</th>
                  <th>Base Cost</th>
                  <th>High (+20%) Cost</th>
                </tr>
              </thead>
              <tbody>
                {compared[0].sensitivity_analysis.map((row, i) => (
                  <tr key={i}>
                    <td style={{ fontWeight: 600 }}>{row.parameter}</td>
                    <td>${row.low_case_cost_usd}</td>
                    <td>${row.base_case_cost_usd}</td>
                    <td>${row.high_case_cost_usd}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {scenarios.length > 0 && (
        <div className="card">
          <div style={{ fontSize: "0.86rem", color: "#64748b" }}>
            Saved scenario history count: <strong>{scenarios.length}</strong>
          </div>
        </div>
      )}
    </div>
  );
}
