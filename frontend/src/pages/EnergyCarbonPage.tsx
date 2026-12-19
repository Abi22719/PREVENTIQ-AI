import { useEffect, useState } from "react";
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
import { Flame, Gauge, Leaf, Play, Zap } from "lucide-react";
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
import type {
  CarbonConfig,
  EnergyCarbonRecord,
  Equipment,
  EquipmentEnergyComparisonItem,
} from "../types";

export function EnergyCarbonPage() {
  const { pushToast } = useToast();
  const [equipment, setEquipment] = useState<Equipment[]>([]);
  const [configs, setConfigs] = useState<CarbonConfig[]>([]);
  const [records, setRecords] = useState<EnergyCarbonRecord[]>([]);
  const [comparison, setComparison] = useState<EquipmentEnergyComparisonItem[]>([]);
  const [equipmentId, setEquipmentId] = useState<number>(0);
  const [configId, setConfigId] = useState<number>(0);
  const [granularity, setGranularity] = useState<"daily" | "weekly" | "monthly">("daily");
  const [hoursPerDay, setHoursPerDay] = useState<number>(14);
  const [activeRecord, setActiveRecord] = useState<EnergyCarbonRecord | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const loadAll = async () => {
    try {
      const [eqRes, cfgRes, recRes, cmpRes] = await Promise.all([
        apiRequest<{ items: Equipment[] }>("/equipment?page=1&page_size=50"),
        apiRequest<CarbonConfig[]>("/energy-carbon/configs"),
        apiRequest<EnergyCarbonRecord[]>("/energy-carbon/records"),
        apiRequest<EquipmentEnergyComparisonItem[]>("/energy-carbon/equipment-comparison"),
      ]);
      const items = eqRes.items || [];
      setEquipment(items);
      setConfigs(cfgRes);
      setRecords(recRes);
      setComparison(cmpRes);
      if (items.length > 0 && equipmentId === 0) setEquipmentId(items[0].id);
      if (cfgRes.length > 0 && configId === 0) setConfigId(cfgRes[0].id);
      if (recRes.length > 0 && !activeRecord) setActiveRecord(recRes[0]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load Energy & Carbon intelligence.");
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  const handleAnalyze = async () => {
    if (!equipmentId) return;
    setBusy(true);
    setError("");
    try {
      const rec = await apiRequest<EnergyCarbonRecord>("/energy-carbon/analyze", {
        method: "POST",
        body: JSON.stringify({
          equipment_id: equipmentId,
          period_granularity: granularity,
          operating_hours_per_day: hoursPerDay,
          emission_config_id: configId || null,
        }),
      });
      setActiveRecord(rec);
      pushToast("Energy & Carbon Calculated", "success", `${rec.total_energy_kwh.toFixed(1)} kWh · ${rec.estimated_carbon_kg_co2e.toFixed(1)} kg CO2e`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Energy & carbon calculation failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Energy &amp; Carbon Intelligence</h1>
          <p className="page-subtitle">
            Sustainability analytics quantifying kWh demand, avoidable wastage, configurable CO2e emissions, and maintenance savings.
          </p>
        </div>
      </div>

      {error && <ErrorState message={error} />}

      <div className="card">
        <div className="grid-4" style={{ alignItems: "flex-end" }}>
          <FilterDropdown
            label="Equipment Asset"
            value={equipmentId}
            onChange={(v) => setEquipmentId(Number(v))}
            options={equipment.map((eq) => ({ value: eq.id, label: `${eq.asset_id} — ${eq.name}` }))}
          />
          <FilterDropdown
            label="Emission Factor Region"
            value={configId}
            onChange={(v) => setConfigId(Number(v))}
            options={configs.map((c) => ({
              value: c.id,
              label: `${c.region_name} (${c.emission_factor_kg_co2e_per_kwh} kg/kWh)`,
            }))}
          />
          <FilterDropdown
            label="Granularity"
            value={granularity}
            onChange={(v) => setGranularity(v as "daily" | "weekly" | "monthly")}
            options={[
              { value: "daily", label: "Daily" },
              { value: "weekly", label: "Weekly" },
              { value: "monthly", label: "Monthly" },
            ]}
          />
          <div>
            <label className="form-label">Operating Hours / Day</label>
            <input type="number" min={1} max={24} className="input" value={hoursPerDay} onChange={(e) => setHoursPerDay(Number(e.target.value))} />
          </div>
        </div>
        <div style={{ marginTop: 14 }}>
          <button type="button" className="btn btn-primary" disabled={busy || !equipmentId} onClick={() => void handleAnalyze()}>
            <Play size={15} />
            {busy ? "Calculating..." : "Analyze Energy & Carbon"}
          </button>
        </div>
      </div>

      {!activeRecord ? (
        <EmptyState
          title="No energy or carbon audit calculated yet"
          description="Select an asset and grid emission factor above to generate sustainability indicators."
        />
      ) : (
        <div style={{ display: "grid", gap: 18 }}>
          <div className="grid-4">
            <KpiCard
              label={`Energy Consumption (${activeRecord.period_granularity})`}
              value={`${activeRecord.total_energy_kwh.toFixed(1)} kWh`}
              icon={<Zap size={16} />}
              subtext={`Baseline: ${activeRecord.baseline_expected_kwh.toFixed(1)} kWh`}
              trend={activeRecord.is_estimated ? "Estimated" : "Measured"}
              trendTone="info"
            />
            <KpiCard
              label="Estimated Carbon Emissions"
              value={`${activeRecord.estimated_carbon_kg_co2e.toFixed(1)} kg`}
              icon={<Flame size={16} />}
              accentColor="#D97706"
              subtext={`Factor: ${activeRecord.emission_factor_used} kg CO2e/kWh`}
              trend="CO2e Footprint"
              trendTone="warning"
            />
            <KpiCard
              label="Potential Energy Savings"
              value={`${activeRecord.potential_savings_kwh.toFixed(1)} kWh`}
              icon={<Leaf size={16} />}
              accentColor="#0F766E"
              subtext={`Wastage identified: ${activeRecord.estimated_wastage_kwh.toFixed(1)} kWh`}
              trend="Preventive Opportunity"
              trendTone="teal"
            />
            <KpiCard
              label="Energy Efficiency"
              value={`${activeRecord.efficiency_score_pct.toFixed(1)}%`}
              icon={<Gauge size={16} />}
              accentColor="#16A34A"
              subtext={activeRecord.emission_factor_source}
              trend={activeRecord.efficiency_score_pct >= 80 ? "High Efficiency" : "Sub-Optimal"}
              trendTone={activeRecord.efficiency_score_pct >= 80 ? "success" : "warning"}
            />
          </div>

          <div className="grid-2">
            <ChartContainer
              title="Energy Consumption & Carbon Trend"
              subtitle="Period energy vs. expected baseline and carbon emissions"
              height={270}
              action={<StatusBadge status="simulated" label={activeRecord.is_estimated ? "Estimated" : "Measured"} />}
            >
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={activeRecord.trend_series}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                  <YAxis />
                  <Tooltip />
                  <Legend />
                  <Line type="monotone" dataKey="energy_kwh" name="Energy (kWh)" stroke="#2563EB" strokeWidth={2} />
                  <Line type="monotone" dataKey="baseline_kwh" name="Baseline (kWh)" stroke="#94A3B8" strokeDasharray="4 4" />
                  <Line type="monotone" dataKey="carbon_kg_co2e" name="Carbon (kg CO2e)" stroke="#0F766E" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </ChartContainer>

            <ChartContainer
              title="Equipment-Wise Energy & Carbon Comparison"
              subtitle="Cumulative footprint across monitored assets"
              height={270}
            >
              {comparison.length === 0 ? (
                <div style={{ display: "flex", alignItems: "center", justifyContent: "center", height: "100%", color: "var(--text-secondary)" }}>
                  Analyze multiple assets to compare footprint.
                </div>
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={comparison}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="asset_id" tick={{ fontSize: 11 }} />
                    <YAxis />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="total_energy_kwh" name="Energy (kWh)" fill="#2563EB" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="estimated_carbon_kg_co2e" name="Carbon (kg CO2e)" fill="#16A34A" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </ChartContainer>
          </div>

          <GeminiInsightPanel
            task="energy_carbon"
            equipmentId={activeRecord.equipment_id}
            title="Gemini Sustainability & Carbon Explanation"
            buttonLabel="Explain Energy & Carbon Trends"
          />

          <div className="card" style={{ marginBottom: 0 }}>
            <h3 className="card-title"><Leaf size={16} /> Assumptions &amp; Emission Factor Source</h3>
            <p style={{ margin: "0 0 8px", fontSize: "0.86rem" }}>
              <strong>Source:</strong> {activeRecord.emission_factor_source} ({records.length} stored evaluations)
            </p>
            <ul style={{ margin: 0, paddingLeft: 18, fontSize: "0.84rem", color: "var(--text-secondary)" }}>
              {activeRecord.assumptions.map((a, idx) => (
                <li key={idx} style={{ marginBottom: 4 }}>{a}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}
