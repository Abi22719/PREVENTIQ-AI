import { useEffect, useState } from "react";
import { Calendar, Cpu, HeartPulse, History, Repeat } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import {
  DataTable,
  EmptyState,
  ErrorState,
  FilterDropdown,
  GeminiInsightPanel,
  KpiCard,
  LoadingSkeleton,
  StatusBadge,
  Timeline,
  type DataTableColumn,
  type TimelineItem,
} from "../components/ui";
import type { Equipment, EquipmentHealthHistory, RecurringPattern } from "../types";

export function EquipmentHealthHistoryPage() {
  const [equipment, setEquipment] = useState<Equipment[]>([]);
  const [equipmentId, setEquipmentId] = useState<number>(0);
  const [history, setHistory] = useState<EquipmentHealthHistory | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadHistory = async (targetId: number) => {
    setLoading(true);
    setError("");
    try {
      const data = await apiRequest<EquipmentHealthHistory>(`/health-history/${targetId}`);
      setHistory(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load equipment failure memory.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const init = async () => {
      try {
        const res = await apiRequest<{ items: Equipment[] }>("/equipment?page=1&page_size=50");
        const items = res.items || [];
        setEquipment(items);
        if (items.length > 0) {
          setEquipmentId(items[0].id);
          await loadHistory(items[0].id);
        } else {
          setLoading(false);
        }
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Failed to load equipment registry.");
        setLoading(false);
      }
    };
    void init();
  }, []);

  const selectedEq = equipment.find((e) => e.id === equipmentId);
  const confirmedFaults = history
    ? history.recurring_patterns.reduce((acc, p) => acc + p.confirmed_count, 0)
    : 0;
  const suspectedCount = history
    ? history.recurring_patterns.reduce((acc, p) => acc + p.suspected_count, 0)
    : 0;
  const computedHealthScore = Math.max(25, Math.min(100, 100 - confirmedFaults * 12 - suspectedCount * 5));

  const patternCols: DataTableColumn<RecurringPattern>[] = [
    { key: "key", header: "Failure Pattern", render: (p) => <strong>{p.pattern_key}</strong> },
    { key: "occ", header: "Occurrences", sortValue: (p) => p.occurrence_count, render: (p) => <span className="tnum">{p.occurrence_count}</span> },
    { key: "conf", header: "Confirmed", render: (p) => <StatusBadge status="confirmed" label={`${p.confirmed_count} confirmed`} /> },
    { key: "susp", header: "Suspected", render: (p) => <StatusBadge status="suspected" label={`${p.suspected_count} suspected`} /> },
    { key: "sum", header: "Summary", render: (p) => <span style={{ fontSize: "0.82rem", color: "var(--text-secondary)" }}>{p.summary}</span> },
  ];

  const timelineItems: TimelineItem[] = (history?.timeline || []).map((ev, idx) => ({
    id: idx,
    title: ev.title,
    subtitle: ev.event_type.replace(/_/g, " ").toUpperCase(),
    timestamp: ev.timestamp.slice(0, 19).replace("T", " "),
    status: ev.certainty_status,
    description: ev.summary,
  }));

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Equipment Health History &amp; Failure Memory</h1>
          <p className="page-subtitle">
            Longitudinal asset memory separating confirmed repair outcomes and component replacements from unconfirmed hypotheses.
          </p>
        </div>
        <div style={{ minWidth: 270 }}>
          <FilterDropdown
            label="Equipment Asset"
            value={equipmentId}
            onChange={(v) => {
              const next = Number(v);
              setEquipmentId(next);
              void loadHistory(next);
            }}
            options={equipment.map((eq) => ({ value: eq.id, label: `${eq.asset_id} — ${eq.name}` }))}
          />
        </div>
      </div>

      {error && <ErrorState message={error} />}
      {loading && <LoadingSkeleton rows={6} />}

      {!loading && !history && (
        <EmptyState
          title="No equipment selected"
          description="Register an equipment asset first to track its longitudinal maintenance and failure memory."
        />
      )}

      {!loading && history && (
        <div style={{ display: "grid", gap: 18 }}>
          <div className="alert alert-info" style={{ marginBottom: 0 }}>
            <strong>Certainty Separation:</strong> {history.memory_distinction_note}
          </div>

          <GeminiInsightPanel
            task="health_history"
            equipmentId={history.equipment_id}
            title="Gemini Equipment Health History Summary"
            buttonLabel="Summarize Failure Memory"
          />

          <div className="grid-4">
            <KpiCard
              label="Asset Profile"
              value={history.asset_id}
              icon={<Cpu size={16} />}
              subtext={`${history.equipment_name}${selectedEq ? ` · ${selectedEq.location}` : ""}`}
            />
            <KpiCard
              label="Health Score (Derived)"
              value={`${computedHealthScore}/100`}
              icon={<HeartPulse size={16} />}
              accentColor={computedHealthScore >= 80 ? "#16A34A" : computedHealthScore >= 60 ? "#D97706" : "#DC2626"}
              subtext={`100 - (12 × ${confirmedFaults} confirmed) - (5 × ${suspectedCount} suspected)`}
              trend={history.current_operating_status}
              trendTone={history.current_operating_status === "operational" ? "success" : "warning"}
            />
            <KpiCard
              label="Timeline Events"
              value={history.total_timeline_events}
              icon={<Calendar size={16} />}
              subtext={`Installed ${history.installation_date}`}
            />
            <KpiCard
              label="Recurring Clusters"
              value={history.recurring_patterns.length}
              icon={<Repeat size={16} />}
              subtext="Historical fault/anomaly patterns"
            />
          </div>

          <div className="card" style={{ marginBottom: 0 }}>
            <h3 className="card-title"><Repeat size={16} /> Recurring Failure Patterns</h3>
            <DataTable
              rows={history.recurring_patterns}
              columns={patternCols}
              rowKey={(p) => p.pattern_key}
              emptyMessage="No recurring failure patterns clustered yet."
            />
          </div>

          <div className="card" style={{ marginBottom: 0 }}>
            <h3 className="card-title"><History size={16} /> Chronological Health &amp; Repair Timeline</h3>
            <Timeline items={timelineItems} />
          </div>
        </div>
      )}
    </div>
  );
}
