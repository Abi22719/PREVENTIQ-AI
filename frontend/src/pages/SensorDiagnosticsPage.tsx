import { useCallback, useEffect, useState } from "react";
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
import { Activity, Play, ShieldAlert, Wifi } from "lucide-react";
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
  Equipment,
  SensorDiagnosticAssessment,
  SensorReading,
  SensorUpload,
} from "../types";

export function SensorDiagnosticsPage() {
  const { pushToast } = useToast();
  const [equipment, setEquipment] = useState<Equipment[]>([]);
  const [assessments, setAssessments] = useState<SensorDiagnosticAssessment[]>([]);
  const [historyChart, setHistoryChart] = useState<Array<Record<string, string | number>>>([]);
  const [equipmentId, setEquipmentId] = useState<number>(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const loadHistoryChart = useCallback(async (targetId: number) => {
    try {
      const uploads = await apiRequest<SensorUpload[]>(`/ingestion/uploads?equipment_id=${targetId}`);
      const imported = (Array.isArray(uploads) ? uploads : []).filter((u) => u.status.startsWith("imported"));
      if (imported.length === 0) {
        setHistoryChart([]);
        return;
      }
      const page = await apiRequest<{ items: SensorReading[] }>(
        `/ingestion/uploads/${imported[0].id}/records?valid_only=true&page=1&page_size=120`
      );
      const map = new Map<string, Record<string, string | number>>();
      for (const r of page.items || []) {
        if (r.numeric_value == null) continue;
        const ts = (r.timestamp || r.raw_timestamp || `R${r.row_index}`).slice(0, 16).replace("T", " ");
        const pt: Record<string, string | number> = map.get(ts) ?? { time: ts };
        pt[r.sensor_name] = Number(r.numeric_value.toFixed(2));
        map.set(ts, pt);
      }
      setHistoryChart(Array.from(map.values()).slice(-24));
    } catch {
      setHistoryChart([]);
    }
  }, []);

  const loadAll = useCallback(
    async (eqFilter?: number) => {
      try {
        const eqRes = await apiRequest<{ items: Equipment[] }>("/equipment?page=1&page_size=50");
        const items = eqRes.items || [];
        setEquipment(items);
        const targetId = eqFilter ?? (equipmentId || (items[0]?.id ?? 0));
        if (targetId && equipmentId === 0) setEquipmentId(targetId);
        const url = targetId
          ? `/sensor-diagnostics/assessments?equipment_id=${targetId}`
          : "/sensor-diagnostics/assessments";
        const rows = await apiRequest<SensorDiagnosticAssessment[]>(url);
        setAssessments(rows);
        if (targetId) await loadHistoryChart(targetId);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Failed to load sensor diagnostics.");
      }
    },
    [equipmentId, loadHistoryChart]
  );

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleAnalyze = async () => {
    if (!equipmentId) return;
    setBusy(true);
    setError("");
    try {
      const created = await apiRequest<SensorDiagnosticAssessment[]>("/sensor-diagnostics/analyze", {
        method: "POST",
        body: JSON.stringify({ equipment_id: equipmentId }),
      });
      setAssessments(created);
      pushToast("Diagnostics Complete", "success", `Assessed ${created.length} sensor channel(s).`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Diagnostic evaluation failed.");
    } finally {
      setBusy(false);
    }
  };

  const healthySensors = assessments.filter((a) => a.sensor_status === "healthy" || a.sensor_status === "normal").length;
  const faultySensors = assessments.filter((a) => a.failure_classification === "faulty_sensor" || a.failure_classification === "sensor_communication_failure").length;
  const eqIssues = assessments.filter((a) => a.failure_classification === "genuine_equipment_malfunction").length;
  const chartKeys = historyChart.length > 0 ? Object.keys(historyChart[0]).filter((k) => k !== "time").slice(0, 4) : [];
  const lineColors = ["#2563EB", "#0F766E", "#D97706", "#DC2626"];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Sensor Failure vs Equipment Failure Intelligence</h1>
          <p className="page-subtitle">
            Distinguishes frozen, missing, or disconnected sensors from genuine HVAC mechanical malfunctions before maintenance dispatch.
          </p>
        </div>
        <div className="flex-row" style={{ alignItems: "flex-end" }}>
          <div style={{ minWidth: 250 }}>
            <FilterDropdown
              label="Equipment Asset"
              value={equipmentId}
              onChange={(v) => {
                const next = Number(v);
                setEquipmentId(next);
                void loadAll(next);
              }}
              options={equipment.map((eq) => ({ value: eq.id, label: `${eq.asset_id} — ${eq.name}` }))}
            />
          </div>
          <button type="button" className="btn btn-primary" disabled={busy || !equipmentId} onClick={() => void handleAnalyze()}>
            <Play size={15} />
            {busy ? "Analyzing Channels..." : "Run Sensor Diagnostics"}
          </button>
        </div>
      </div>

      {error && <ErrorState message={error} />}

      <div className="alert alert-info">
        <strong>Diagnostic Safety Guarantee:</strong> A faulty, frozen, or disconnected sensor is never automatically classified as an equipment mechanical fault.
      </div>

      {equipmentId > 0 && (
        <div style={{ marginBottom: 18 }}>
          <GeminiInsightPanel
            task="sensor_diagnostics"
            equipmentId={equipmentId}
            title="Gemini Sensor vs Equipment Diagnostic Analysis"
            buttonLabel="Analyze Sensor Reliability"
          />
        </div>
      )}

      <div className="grid-4" style={{ marginBottom: 18 }}>
        <KpiCard label="Channels Assessed" value={assessments.length} icon={<Wifi size={16} />} subtext="Latest telemetry diagnostic sweep" />
        <KpiCard label="Healthy Sensors" value={healthySensors} icon={<Activity size={16} />} accentColor="#16A34A" subtext="Active connection & valid signal" />
        <KpiCard label="Sensor Faults / Comms" value={faultySensors} icon={<ShieldAlert size={16} />} accentColor="#D97706" subtext="Frozen, clipped, or missing stream" />
        <KpiCard label="Equipment Abnormalities" value={eqIssues} icon={<ShieldAlert size={16} />} accentColor="#DC2626" subtext="Corroborated physical equipment issues" />
      </div>

      {historyChart.length > 0 && chartKeys.length > 0 && (
        <div style={{ marginBottom: 18 }}>
          <ChartContainer title="Sensor Reading History" subtitle="Recent uploaded channel trajectories" height={250}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={historyChart}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="time" tick={{ fontSize: 10 }} />
                <YAxis />
                <Tooltip />
                <Legend />
                {chartKeys.map((k, idx) => (
                  <Line key={k} type="monotone" dataKey={k} stroke={lineColors[idx % lineColors.length]} dot={false} strokeWidth={2} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </ChartContainer>
        </div>
      )}

      {assessments.length === 0 ? (
        <EmptyState
          title="No sensor diagnostic assessments yet"
          description="Select an asset and click Run Sensor Diagnostics to check sensor connection status, freshness, missing gaps, and equipment health."
        />
      ) : (
        <div style={{ display: "grid", gap: 14 }}>
          {assessments.map((a) => (
            <div className="card" key={a.id} style={{ marginBottom: 0 }}>
              <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 10, marginBottom: 10 }}>
                <div>
                  <strong style={{ fontSize: "0.98rem" }}>{a.sensor_name}</strong>{" "}
                  <span style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>({a.sensor_type})</span>
                  <div style={{ fontSize: "0.84rem", color: "var(--text-primary)", marginTop: 3 }}>{a.detected_issue}</div>
                </div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                  <StatusBadge status={a.failure_classification} />
                  <StatusBadge status={a.sensor_status} label={`Sensor: ${a.sensor_status}`} />
                  <StatusBadge status={a.equipment_status} label={`Equipment: ${a.equipment_status}`} />
                  <StatusBadge status="info" tone="info" label={`${Math.round(a.diagnostic_confidence * 100)}% conf.`} />
                </div>
              </div>

              <div className="grid-2" style={{ gap: 14, fontSize: "0.83rem" }}>
                <div>
                  <strong>Supporting Evidence:</strong>
                  <ul style={{ margin: "4px 0 0", paddingLeft: 18, color: "var(--text-secondary)" }}>
                    {a.supporting_evidence.map((ev, idx) => (
                      <li key={idx}>{ev}</li>
                    ))}
                  </ul>
                </div>
                <div>
                  <strong>Recommended Verification Steps:</strong>
                  <ul style={{ margin: "4px 0 0", paddingLeft: 18, color: "var(--text-secondary)" }}>
                    {a.recommended_verification_steps.map((st, idx) => (
                      <li key={idx}>{st}</li>
                    ))}
                  </ul>
                </div>
              </div>
              <div style={{ fontSize: "0.76rem", color: "var(--text-muted)", marginTop: 10, borderTop: "1px solid var(--border)", paddingTop: 8 }}>
                {a.sensor_fault_disclaimer}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
