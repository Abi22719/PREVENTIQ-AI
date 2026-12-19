import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { FileText, Leaf, Moon, Settings, ShieldAlert, Sun } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useTheme } from "../context/ThemeContext";
import { useToast } from "../context/ToastContext";
import {
  DataTable,
  ErrorState,
  KpiCard,
  StatusBadge,
  type DataTableColumn,
} from "../components/ui";
import type {
  CarbonConfig,
  EarlyWarningAlert,
  EnergyCarbonRecord,
  FailureInvestigationReport,
} from "../types";

export function ReportsSettingsPage({ mode }: { mode: "reports" | "settings" }) {
  const { theme, toggleTheme } = useTheme();
  const { pushToast } = useToast();

  const [reports, setReports] = useState<FailureInvestigationReport[]>([]);
  const [energyRecords, setEnergyRecords] = useState<EnergyCarbonRecord[]>([]);
  const [alerts, setAlerts] = useState<EarlyWarningAlert[]>([]);
  const [carbonConfigs, setCarbonConfigs] = useState<CarbonConfig[]>([]);
  const [regionName, setRegionName] = useState("Global Grid Default");
  const [factor, setFactor] = useState(0.41);
  const [tariff, setTariff] = useState(0.14);
  const [error, setError] = useState("");

  useEffect(() => {
    const load = async () => {
      try {
        const [inv, eng, al, cfg] = await Promise.all([
          apiRequest<FailureInvestigationReport[]>("/investigation-agent/reports"),
          apiRequest<EnergyCarbonRecord[]>("/energy-carbon/records"),
          apiRequest<EarlyWarningAlert[]>("/early-warnings/alerts"),
          apiRequest<CarbonConfig[]>("/energy-carbon/configs"),
        ]);
        setReports(inv);
        setEnergyRecords(eng);
        setAlerts(al);
        setCarbonConfigs(cfg);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Failed to load platform reports/settings.");
      }
    };
    void load();
  }, []);

  const handleAddCarbonConfig = async () => {
    setError("");
    try {
      const saved = await apiRequest<CarbonConfig>("/energy-carbon/configs", {
        method: "PUT",
        body: JSON.stringify({
          region_name: regionName,
          emission_factor_kg_co2e_per_kwh: factor,
          source_reference: "Operator-configured grid factor",
          electricity_tariff_per_kwh: tariff,
        }),
      });
      setCarbonConfigs((prev) => [saved, ...prev.filter((c) => c.id !== saved.id)]);
      pushToast("Emission Factor Saved", "success", `${saved.region_name} (${saved.emission_factor_kg_co2e_per_kwh} kg CO2e/kWh)`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save carbon configuration (Admin/FM required).");
    }
  };

  if (mode === "settings") {
    return (
      <div>
        <div className="page-header">
          <div>
            <h1 className="page-title">Settings &amp; Policies</h1>
            <p className="page-subtitle">
              Manage appearance theme, grid electricity emission factors, quality thresholds, and platform governance.
            </p>
          </div>
        </div>
        {error && <ErrorState message={error} />}

        <div className="grid-2">
          <div className="card" style={{ marginBottom: 0 }}>
            <h3 className="card-title"><Settings size={16} /> Electricity Carbon Emission Factor</h3>
            <div className="form-group">
              <label className="form-label">Grid / Region Name</label>
              <input className="input" value={regionName} onChange={(e) => setRegionName(e.target.value)} />
            </div>
            <div className="grid-2" style={{ gap: 10, marginBottom: 14 }}>
              <div>
                <label className="form-label">Emission Factor (kg CO2e/kWh)</label>
                <input type="number" step="0.01" className="input" value={factor} onChange={(e) => setFactor(Number(e.target.value))} />
              </div>
              <div>
                <label className="form-label">Electricity Tariff ($/kWh)</label>
                <input type="number" step="0.01" className="input" value={tariff} onChange={(e) => setTariff(Number(e.target.value))} />
              </div>
            </div>
            <button type="button" className="btn btn-primary" onClick={() => void handleAddCarbonConfig()}>
              Save Emission Factor
            </button>
            <div style={{ marginTop: 12, fontSize: "0.8rem", color: "var(--text-secondary)" }}>
              Active Grid Factors: {carbonConfigs.map((c) => `${c.region_name} (${c.emission_factor_kg_co2e_per_kwh})`).join(" · ")}
            </div>
          </div>

          <div className="card" style={{ marginBottom: 0 }}>
            <h3 className="card-title">Interface &amp; Governance Shortcuts</h3>
            <div style={{ display: "grid", gap: 10 }}>
              <button type="button" className="btn btn-secondary" onClick={toggleTheme} style={{ justifyContent: "flex-start" }}>
                {theme === "light" ? <Moon size={15} /> : <Sun size={15} />}
                Switch to {theme === "light" ? "Industrial Dark Mode" : "Light Mode"}
              </button>
              <Link to="/quality" className="btn btn-secondary" style={{ justifyContent: "flex-start" }}>Sensor Trust &amp; Quality Thresholds</Link>
              <Link to="/early-warnings" className="btn btn-secondary" style={{ justifyContent: "flex-start" }}>Early Warning &amp; Criticality Rules</Link>
              <Link to="/profile" className="btn btn-secondary" style={{ justifyContent: "flex-start" }}>User Profile &amp; Security</Link>
              <Link to="/audit-logs" className="btn btn-secondary" style={{ justifyContent: "flex-start" }}>System Audit Trail</Link>
            </div>
          </div>
        </div>
      </div>
    );
  }

  const reportCols: DataTableColumn<FailureInvestigationReport>[] = [
    { key: "id", header: "Report", render: (r) => <span className="mono">#{r.id}</span> },
    { key: "eq", header: "Equipment", render: (r) => <strong>{r.equipment_name || `#${r.equipment_id}`}</strong> },
    { key: "abn", header: "Detected Abnormality", render: (r) => r.detected_abnormality },
    { key: "conf", header: "Confidence", render: (r) => <StatusBadge status={r.investigation_confidence_label} tone="info" /> },
    { key: "act", header: "Open", render: () => <Link to="/investigation-agent" className="btn btn-secondary btn-sm">Open Report</Link> },
  ];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Reports &amp; Analytics</h1>
          <p className="page-subtitle">
            Consolidated executive summary across AI failure investigations, sustainability carbon audits, and warning escalations.
          </p>
        </div>
      </div>

      {error && <ErrorState message={error} />}

      <div className="grid-3" style={{ marginBottom: 18 }}>
        <KpiCard label="AI Failure Investigations" value={reports.length} icon={<FileText size={16} />} subtext="Evidence-backed root cause reports" />
        <KpiCard label="Energy & Carbon Audits" value={energyRecords.length} icon={<Leaf size={16} />} accentColor="#0F766E" subtext="Calculated footprint evaluations" />
        <KpiCard label="Early Warning Evaluations" value={alerts.length} icon={<ShieldAlert size={16} />} accentColor="#D97706" subtext="Tracked risk level checks" />
      </div>

      <div className="card" style={{ marginBottom: 0 }}>
        <h3 className="card-title"><FileText size={16} /> Investigation Summary Registry</h3>
        <DataTable rows={reports} columns={reportCols} rowKey={(r) => r.id} emptyMessage="No investigation reports generated yet." />
      </div>
    </div>
  );
}
