import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, Play, ShieldAlert, Sliders } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import {
  DataTable,
  ErrorState,
  FilterDropdown,
  GeminiInsightPanel,
  KpiCard,
  Modal,
  StatusBadge,
  type DataTableColumn,
} from "../components/ui";
import type { EarlyWarningAlert, EarlyWarningConfig, Equipment } from "../types";

export function EarlyWarningPage() {
  const { hasRole } = useAuth();
  const { pushToast } = useToast();

  const [equipment, setEquipment] = useState<Equipment[]>([]);
  const [alerts, setAlerts] = useState<EarlyWarningAlert[]>([]);
  const [configs, setConfigs] = useState<EarlyWarningConfig[]>([]);
  const [equipmentId, setEquipmentId] = useState<number>(0);
  const [severityFilter, setSeverityFilter] = useState<string>("all");
  const [eqFilter, setEqFilter] = useState<string>("all");
  const [showConfigModal, setShowConfigModal] = useState(false);

  const [criticality, setCriticality] = useState<string>("high");
  const [attentionRate, setAttentionRate] = useState<number>(0.05);
  const [warningRate, setWarningRate] = useState<number>(0.15);
  const [criticalRate, setCriticalRate] = useState<number>(0.3);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const loadAll = async () => {
    try {
      const [eqRes, alertRes, cfgRes] = await Promise.all([
        apiRequest<{ items: Equipment[] }>("/equipment?page=1&page_size=50"),
        apiRequest<EarlyWarningAlert[]>("/early-warnings/alerts"),
        apiRequest<EarlyWarningConfig[]>("/early-warnings/configs"),
      ]);
      const items = eqRes.items || [];
      setEquipment(items);
      setAlerts(alertRes);
      setConfigs(cfgRes);
      if (items.length > 0 && equipmentId === 0) setEquipmentId(items[0].id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load early warning alerts.");
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  const handleEvaluate = async () => {
    if (!equipmentId) return;
    setBusy(true);
    setError("");
    try {
      const alert = await apiRequest<EarlyWarningAlert>("/early-warnings/evaluate", {
        method: "POST",
        body: JSON.stringify({ equipment_id: equipmentId }),
      });
      pushToast("Risk Evaluated", alert.warning_level === "CRITICAL" ? "warning" : "success", `Level: ${alert.warning_level}`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Early warning evaluation failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleAcknowledge = async (alertId: number) => {
    setError("");
    try {
      await apiRequest<EarlyWarningAlert>(`/early-warnings/alerts/${alertId}/acknowledge`, { method: "POST" });
      pushToast("Alert Acknowledged", "success", `Alert #${alertId} marked acknowledged.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to acknowledge alert.");
    }
  };

  const handleSaveConfig = async () => {
    setError("");
    try {
      await apiRequest<EarlyWarningConfig>("/early-warnings/configs", {
        method: "PUT",
        body: JSON.stringify({
          equipment_id: equipmentId || null,
          criticality,
          attention_anomaly_rate: attentionRate,
          warning_anomaly_rate: warningRate,
          critical_anomaly_rate: criticalRate,
          trend_slope_threshold: 0.15,
          repeated_anomaly_window_count: 3,
        }),
      });
      setShowConfigModal(false);
      pushToast("Policy Saved", "success", "Updated early warning thresholds & criticality.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update thresholds.");
    }
  };

  const filteredAlerts = useMemo(() => {
    return alerts.filter((a) => {
      if (severityFilter !== "all" && a.warning_level !== severityFilter) return false;
      if (eqFilter !== "all" && a.equipment_id !== Number(eqFilter)) return false;
      return true;
    });
  }, [alerts, severityFilter, eqFilter]);

  const counts = useMemo(() => {
    return {
      normal: alerts.filter((a) => a.warning_level === "NORMAL").length,
      attention: alerts.filter((a) => a.warning_level === "ATTENTION").length,
      warning: alerts.filter((a) => a.warning_level === "WARNING").length,
      critical: alerts.filter((a) => a.warning_level === "CRITICAL").length,
    };
  }, [alerts]);

  const columns: DataTableColumn<EarlyWarningAlert>[] = [
    {
      key: "eq",
      header: "Equipment",
      sortValue: (a) => a.equipment_name || `#${a.equipment_id}`,
      render: (a) => <strong>{a.equipment_name || `Asset #${a.equipment_id}`}</strong>,
    },
    {
      key: "level",
      header: "Level",
      sortValue: (a) => a.warning_level,
      render: (a) => (
        <div>
          <StatusBadge status={a.warning_level} />
          <div style={{ fontSize: "0.72rem", color: "var(--text-secondary)", marginTop: 2 }}>
            Escalation L{a.escalation_level}
          </div>
        </div>
      ),
    },
    {
      key: "cond",
      header: "Detected Condition & Evidence",
      render: (a) => (
        <div style={{ fontSize: "0.82rem" }}>
          <div style={{ fontWeight: 500 }}>{a.detected_abnormality}</div>
          <div style={{ color: "var(--text-secondary)", marginTop: 2 }}>
            {a.supporting_evidence[0] || "Evaluated against configured thresholds"}
          </div>
        </div>
      ),
    },
    {
      key: "rec",
      header: "Recommended Action",
      render: (a) => <span style={{ fontSize: "0.82rem" }}>{a.recommended_action}</span>,
    },
    {
      key: "status",
      header: "Ack Status",
      render: (a) => <StatusBadge status={a.alert_status} />,
    },
    {
      key: "actions",
      header: "Actions",
      render: (a) => (
        <div style={{ display: "flex", gap: 6 }}>
          <Link to="/investigation-agent" className="btn btn-secondary btn-sm">Investigate</Link>
          {a.alert_status === "active" && (
            <button type="button" className="btn btn-primary btn-sm" onClick={() => void handleAcknowledge(a.id)}>
              Acknowledge
            </button>
          )}
        </div>
      ),
    },
  ];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Early Warning &amp; Risk Escalation</h1>
          <p className="page-subtitle">
            Evaluates NORMAL, ATTENTION, WARNING, and CRITICAL risk escalations from anomaly persistence, trend slope, and equipment criticality.
          </p>
        </div>
        <div className="flex-row" style={{ alignItems: "flex-end" }}>
          <div style={{ minWidth: 220 }}>
            <FilterDropdown
              label="Asset to Evaluate"
              value={equipmentId}
              onChange={(v) => setEquipmentId(Number(v))}
              options={equipment.map((eq) => ({ value: eq.id, label: `${eq.asset_id} — ${eq.name}` }))}
            />
          </div>
          <button type="button" className="btn btn-primary" disabled={busy || !equipmentId} onClick={() => void handleEvaluate()}>
            <Play size={15} /> {busy ? "Evaluating..." : "Evaluate Risk"}
          </button>
          {hasRole("Admin", "Facility Manager") && (
            <button type="button" className="btn btn-secondary" onClick={() => setShowConfigModal(true)}>
              <Sliders size={15} /> Thresholds ({configs.length})
            </button>
          )}
        </div>
      </div>

      {error && <ErrorState message={error} />}

      <div className="grid-4" style={{ marginBottom: 18 }}>
        <KpiCard label="NORMAL" value={counts.normal} icon={<CheckCircle2 size={16} />} accentColor="#16A34A" subtext="Within configured limits" />
        <KpiCard label="ATTENTION" value={counts.attention} icon={<AlertTriangle size={16} />} accentColor="#2563EB" subtext="Early trend shift detected" />
        <KpiCard label="WARNING" value={counts.warning} icon={<AlertTriangle size={16} />} accentColor="#D97706" subtext="Persistent anomaly — schedule check" />
        <KpiCard label="CRITICAL" value={counts.critical} icon={<ShieldAlert size={16} />} accentColor="#DC2626" subtext="Urgent inspection recommended" />
      </div>

      {equipmentId > 0 && (
        <div style={{ marginBottom: 18 }}>
          <GeminiInsightPanel
            task="early_warning"
            equipmentId={equipmentId}
            title="Gemini Early Warning Risk Explanation"
            buttonLabel="Explain Warning Escalation"
          />
        </div>
      )}

      <div className="card" style={{ marginBottom: 0 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: 12, flexWrap: "wrap", marginBottom: 14 }}>
          <h3 className="card-title" style={{ margin: 0 }}><ShieldAlert size={16} /> Alert Escalation History</h3>
          <div className="flex-row">
            <div style={{ minWidth: 150 }}>
              <FilterDropdown
                value={severityFilter}
                onChange={setSeverityFilter}
                options={[
                  { value: "all", label: "All Severities" },
                  { value: "CRITICAL", label: "CRITICAL" },
                  { value: "WARNING", label: "WARNING" },
                  { value: "ATTENTION", label: "ATTENTION" },
                  { value: "NORMAL", label: "NORMAL" },
                ]}
              />
            </div>
            <div style={{ minWidth: 180 }}>
              <FilterDropdown
                value={eqFilter}
                onChange={setEqFilter}
                options={[
                  { value: "all", label: "All Equipment" },
                  ...equipment.map((eq) => ({ value: String(eq.id), label: eq.asset_id })),
                ]}
              />
            </div>
          </div>
        </div>

        <DataTable
          rows={filteredAlerts}
          columns={columns}
          rowKey={(a) => a.id}
          searchPlaceholder="Filter alerts by abnormality or asset..."
          searchableText={(a) => `${a.equipment_name || ""} ${a.detected_abnormality} ${a.warning_level}`}
          emptyMessage="No early warning alerts match the current filter."
        />
      </div>

      <Modal
        open={showConfigModal}
        title="Configure Warning Thresholds & Criticality"
        onClose={() => setShowConfigModal(false)}
        footer={
          <>
            <button type="button" className="btn btn-secondary" onClick={() => setShowConfigModal(false)}>Cancel</button>
            <button type="button" className="btn btn-primary" onClick={() => void handleSaveConfig()}>Save Threshold Policy</button>
          </>
        }
      >
        <div className="grid-2" style={{ gap: 12 }}>
          <FilterDropdown
            label="Equipment Criticality"
            value={criticality}
            onChange={setCriticality}
            options={[
              { value: "low", label: "Low" },
              { value: "medium", label: "Medium" },
              { value: "high", label: "High" },
              { value: "critical", label: "Critical" },
            ]}
          />
          <div>
            <label className="form-label">Attention Anomaly Rate</label>
            <input type="number" step="0.01" className="input" value={attentionRate} onChange={(e) => setAttentionRate(Number(e.target.value))} />
          </div>
          <div>
            <label className="form-label">Warning Anomaly Rate</label>
            <input type="number" step="0.01" className="input" value={warningRate} onChange={(e) => setWarningRate(Number(e.target.value))} />
          </div>
          <div>
            <label className="form-label">Critical Anomaly Rate</label>
            <input type="number" step="0.01" className="input" value={criticalRate} onChange={(e) => setCriticalRate(Number(e.target.value))} />
          </div>
        </div>
      </Modal>
    </div>
  );
}
