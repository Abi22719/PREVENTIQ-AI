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
import { Clock, DollarSign, GitCompare, Play, ShieldAlert } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useToast } from "../context/ToastContext";
import {
  ChartContainer,
  EmptyState,
  ErrorState,
  FilterDropdown,
  GeminiInsightPanel,
  KpiCard,
  StatusBadge,
} from "../components/ui";
import type { Equipment, WhatIfComparison } from "../types";

export function WhatIfDecisionPage() {
  const { pushToast } = useToast();
  const [equipment, setEquipment] = useState<Equipment[]>([]);
  const [equipmentId, setEquipmentId] = useState<number>(0);
  const [horizonDays, setHorizonDays] = useState<number>(30);
  const [delayDays, setDelayDays] = useState<number>(14);
  const [tempIncrease, setTempIncrease] = useState<number>(2.5);
  const [tariff, setTariff] = useState<number>(0.14);
  const [result, setResult] = useState<WhatIfComparison | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const loadEq = async () => {
      try {
        const res = await apiRequest<{ items: Equipment[] }>("/equipment?page=1&page_size=50");
        const items = res.items || [];
        setEquipment(items);
        if (items.length > 0) setEquipmentId(items[0].id);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Failed to load equipment list.");
      }
    };
    void loadEq();
  }, []);

  const handleEvaluate = async () => {
    if (!equipmentId) return;
    setBusy(true);
    setError("");
    try {
      const data = await apiRequest<WhatIfComparison>("/what-if/evaluate", {
        method: "POST",
        body: JSON.stringify({
          equipment_id: equipmentId,
          horizon_days: horizonDays,
          delay_days: delayDays,
          operating_temp_increase_c: tempIncrease,
          electricity_rate_per_kwh: tariff,
        }),
      });
      setResult(data);
      pushToast("Scenarios Simulated", "success", `Compared ${data.scenarios.length} maintenance decision paths.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to evaluate what-if scenarios.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">What-If Decision Intelligence</h1>
          <p className="page-subtitle">
            Simulate maintenance decisions side-by-side before execution — comparing estimated cost, downtime, energy impact, and operational risk.
          </p>
        </div>
      </div>

      {error && <ErrorState message={error} />}

      <div className="card">
        <h3 className="card-title"><GitCompare size={16} /> Scenario Creation Panel</h3>
        <div className="grid-4" style={{ marginBottom: 14 }}>
          <FilterDropdown
            label="Equipment Asset"
            value={equipmentId}
            onChange={(v) => setEquipmentId(Number(v))}
            options={equipment.map((eq) => ({ value: eq.id, label: `${eq.asset_id} — ${eq.name}` }))}
          />
          <div>
            <label className="form-label">Simulation Horizon (days)</label>
            <input type="number" min={1} max={365} className="input" value={horizonDays} onChange={(e) => setHorizonDays(Number(e.target.value))} />
          </div>
          <div>
            <label className="form-label">Maintenance Delay (days)</label>
            <input type="number" min={0} max={180} className="input" value={delayDays} onChange={(e) => setDelayDays(Number(e.target.value))} />
          </div>
          <div>
            <label className="form-label">Operating Temp Delta (+°C)</label>
            <input type="number" step="0.5" min={-10} max={15} className="input" value={tempIncrease} onChange={(e) => setTempIncrease(Number(e.target.value))} />
          </div>
        </div>
        <div className="flex-row" style={{ alignItems: "flex-end" }}>
          <div style={{ width: 180 }}>
            <label className="form-label">Electricity Rate ($/kWh)</label>
            <input type="number" step="0.01" className="input" value={tariff} onChange={(e) => setTariff(Number(e.target.value))} />
          </div>
          <button type="button" className="btn btn-primary" disabled={busy || !equipmentId} onClick={() => void handleEvaluate()}>
            <Play size={15} />
            {busy ? "Simulating..." : "Run What-If Comparison"}
          </button>
        </div>
      </div>

      {!result ? (
        <EmptyState
          title="No scenarios simulated yet"
          description="Configure horizon, delay duration, and temperature stress above, then click Run What-If Comparison."
        />
      ) : (
        <div style={{ display: "grid", gap: 18 }}>
          <div className="alert alert-info" style={{ marginBottom: 0 }}>
            <strong>Simulated Estimate Boundary:</strong> {result.simulation_notice}
          </div>

          <GeminiInsightPanel
            task="what_if"
            equipmentId={result.equipment_id}
            title="Gemini What-If Decision Explanation"
            buttonLabel="Explain Scenario Trade-offs"
            extraContext={{
              lowest_cost_scenario: result.lowest_cost_scenario,
              lowest_downtime_scenario: result.lowest_downtime_scenario,
              lowest_risk_scenario: result.lowest_risk_scenario,
              scenarios: result.scenarios,
            }}
          />

          <div className="grid-3">
            <KpiCard label="Lowest Estimated Cost" value={result.lowest_cost_scenario} icon={<DollarSign size={16} />} trend="Simulated Optimum" trendTone="info" />
            <KpiCard label="Lowest Estimated Downtime" value={result.lowest_downtime_scenario} icon={<Clock size={16} />} trend="Availability Focus" trendTone="teal" />
            <KpiCard label="Lowest Residual Risk" value={result.lowest_risk_scenario} icon={<ShieldAlert size={16} />} trend="Risk Mitigation" trendTone="success" />
          </div>

          <div className="grid-2">
            <ChartContainer title="Cost & Energy Impact Comparison" subtitle="Simulated values across scenarios" height={280} action={<StatusBadge status="simulated" />}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={result.scenarios}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="scenario_name" tick={{ fontSize: 10 }} />
                  <YAxis />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="estimated_cost_usd" name="Est. Cost ($)" fill="#2563EB" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="estimated_energy_kwh" name="Est. Energy (kWh)" fill="#0F766E" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </ChartContainer>

            <ChartContainer title="Downtime & Risk Score Comparison" subtitle="Estimated hours vs. residual risk %" height={280} action={<StatusBadge status="simulated" />}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={result.scenarios.map((s) => ({
                    ...s,
                    risk_pct: Math.round(s.risk_score * 100),
                  }))}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="scenario_name" tick={{ fontSize: 10 }} />
                  <YAxis />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="estimated_downtime_hours" name="Downtime (hrs)" fill="#D97706" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="risk_pct" name="Risk Score (%)" fill="#DC2626" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </ChartContainer>
          </div>

          <div className="grid-2">
            {result.scenarios.map((s) => (
              <div className="card" key={s.scenario_id} style={{ marginBottom: 0 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 8, marginBottom: 10 }}>
                  <div>
                    <h4 style={{ margin: 0, fontSize: "0.98rem" }}>{s.scenario_name}</h4>
                    <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)", marginTop: 2 }}>{s.question_answered}</div>
                  </div>
                  <div style={{ display: "flex", gap: 6 }}>
                    <StatusBadge status="simulated" label="Simulated Estimate" />
                    <StatusBadge status={s.risk_level} />
                  </div>
                </div>

                <div className="grid-3" style={{ gap: 10, padding: "10px 0", borderTop: "1px solid var(--border)", borderBottom: "1px solid var(--border)", marginBottom: 10 }}>
                  <div>
                    <div style={{ fontSize: "0.72rem", color: "var(--text-secondary)" }}>Est. Cost</div>
                    <strong className="tnum">${s.estimated_cost_usd.toFixed(0)}</strong>
                  </div>
                  <div>
                    <div style={{ fontSize: "0.72rem", color: "var(--text-secondary)" }}>Est. Downtime</div>
                    <strong className="tnum">{s.estimated_downtime_hours.toFixed(1)} hrs</strong>
                  </div>
                  <div>
                    <div style={{ fontSize: "0.72rem", color: "var(--text-secondary)" }}>Est. Energy</div>
                    <strong className="tnum">{s.estimated_energy_kwh.toFixed(0)} kWh</strong>
                  </div>
                </div>

                <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)" }}>
                  <strong>Assumptions:</strong>
                  <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
                    {s.assumptions.map((a, idx) => (
                      <li key={idx}>{a}</li>
                    ))}
                  </ul>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
