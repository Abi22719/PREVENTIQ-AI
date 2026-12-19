import { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, Cpu, FileSearch, HelpCircle, Play } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useToast } from "../context/ToastContext";
import {
  EmptyState,
  ErrorState,
  FilterDropdown,
  GeminiInsightPanel,
  LoadingSkeleton,
  ReportPreview,
  StatusBadge,
  Timeline,
  type TimelineItem,
} from "../components/ui";
import type { Equipment, FailureInvestigationReport } from "../types";

export function InvestigationAgentPage() {
  const { pushToast } = useToast();
  const [equipment, setEquipment] = useState<Equipment[]>([]);
  const [reports, setReports] = useState<FailureInvestigationReport[]>([]);
  const [selectedEquipmentId, setSelectedEquipmentId] = useState<number>(0);
  const [activeReport, setActiveReport] = useState<FailureInvestigationReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const loadData = async () => {
      setLoading(true);
      try {
        const [eqData, repData] = await Promise.all([
          apiRequest<{ items: Equipment[] }>("/equipment?page=1&page_size=50"),
          apiRequest<FailureInvestigationReport[]>("/investigation-agent/reports"),
        ]);
        const eqItems = eqData.items || [];
        setEquipment(eqItems);
        setReports(repData);
        if (eqItems.length > 0) setSelectedEquipmentId(eqItems[0].id);
        if (repData.length > 0) setActiveReport(repData[0]);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Failed to load investigation workspace.");
      } finally {
        setLoading(false);
      }
    };
    void loadData();
  }, []);

  const handleInvestigate = async () => {
    if (!selectedEquipmentId) return;
    setBusy(true);
    setError("");
    try {
      const rep = await apiRequest<FailureInvestigationReport>("/investigation-agent/investigate", {
        method: "POST",
        body: JSON.stringify({ equipment_id: selectedEquipmentId }),
      });
      setActiveReport(rep);
      setReports((prev) => [rep, ...prev.filter((r) => r.id !== rep.id)]);
      pushToast("Investigation Complete", "success", `Report #${rep.id} generated (${rep.investigation_confidence_label} confidence).`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Investigation run failed.";
      setError(msg);
      pushToast("Investigation Blocked", "error", msg);
    } finally {
      setBusy(false);
    }
  };

  const selectedEq = equipment.find((e) => e.id === (activeReport?.equipment_id ?? selectedEquipmentId));

  const timelineItems: TimelineItem[] = activeReport
    ? [
        {
          id: "abn",
          title: "Abnormality Detected in Predictive Pipeline",
          timestamp: new Date(activeReport.created_at).toLocaleString(),
          status: activeReport.status,
          description: activeReport.detected_abnormality,
        },
        ...(activeReport.historical_incidents_used || []).map((inc, idx) => ({
          id: `hist-${idx}`,
          title: `Historical Context Retrieved: ${String(inc.title || "Past Event")}`,
          timestamp: String(inc.timestamp || "").slice(0, 16) || "Prior record",
          status: String(inc.certainty_status || "informational"),
          description: String(inc.summary || JSON.stringify(inc)),
        })),
        {
          id: "rep",
          title: "AI Investigation Report Synthesized",
          timestamp: new Date(activeReport.created_at).toLocaleString(),
          status: activeReport.investigation_confidence_label,
          description: `Ranked ${activeReport.possible_causes.length} hypothesis(es) with ${activeReport.missing_evidence.length} identified evidence gap(s).`,
        },
      ]
    : [];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">AI Failure Investigation Agent</h1>
          <p className="page-subtitle">
            Synthesizes abnormal telemetry, equipment specifications, failure memory, and competing hypotheses with explicit missing-evidence tracking.
          </p>
        </div>
        <div className="flex-row" style={{ alignItems: "flex-end" }}>
          <div style={{ minWidth: 260 }}>
            <FilterDropdown
              label="Target Asset"
              value={selectedEquipmentId}
              onChange={(v) => setSelectedEquipmentId(Number(v))}
              options={equipment.map((eq) => ({
                value: eq.id,
                label: `${eq.asset_id} — ${eq.name} (${eq.category})`,
              }))}
            />
          </div>
          <button type="button" className="btn btn-primary" disabled={busy || !selectedEquipmentId} onClick={() => void handleInvestigate()}>
            <Play size={15} />
            {busy ? "Investigating..." : "Generate Investigation Report"}
          </button>
        </div>
      </div>

      {error && <ErrorState message={error} />}
      {loading && <LoadingSkeleton rows={6} />}

      {!loading && !activeReport && (
        <EmptyState
          title="No investigation report selected"
          description="Select an HVAC asset with an active Fault Detection run and click Generate Investigation Report."
          icon={<FileSearch size={20} />}
        />
      )}

      {!loading && activeReport && (
        <div style={{ display: "grid", gap: 18 }}>
          <div className="grid-2" style={{ alignItems: "start" }}>
            <div style={{ display: "grid", gap: 16 }}>
              {selectedEq && (
                <div className="card" style={{ marginBottom: 0 }}>
                  <h3 className="card-title"><Cpu size={16} /> Equipment Information Panel</h3>
                  <div className="grid-2" style={{ gap: 10, fontSize: "0.85rem" }}>
                    <div><span style={{ color: "var(--text-secondary)" }}>Asset ID:</span> <strong className="mono">{selectedEq.asset_id}</strong></div>
                    <div><span style={{ color: "var(--text-secondary)" }}>Status:</span> <StatusBadge status={selectedEq.operating_status} /></div>
                    <div><span style={{ color: "var(--text-secondary)" }}>Model:</span> <strong>{selectedEq.manufacturer} {selectedEq.model}</strong></div>
                    <div><span style={{ color: "var(--text-secondary)" }}>Location:</span> <strong>{selectedEq.location}</strong></div>
                  </div>
                </div>
              )}

              <div className="card" style={{ marginBottom: 0 }}>
                <h3 className="card-title"><AlertCircle size={16} /> Abnormal Sensor Readings &amp; Baseline</h3>
                <pre
                  style={{
                    background: "var(--bg-subtle)",
                    border: "1px solid var(--border)",
                    padding: 12,
                    borderRadius: 8,
                    fontSize: "0.78rem",
                    overflowX: "auto",
                    margin: 0,
                  }}
                >
                  {JSON.stringify(
                    {
                      abnormal_readings: activeReport.abnormal_readings,
                      historical_operating_conditions: activeReport.historical_operating_conditions,
                    },
                    null,
                    2
                  )}
                </pre>
              </div>

              <div className="card" style={{ marginBottom: 0 }}>
                <h3 className="card-title"><HelpCircle size={16} /> Missing Evidence &amp; Data Gaps</h3>
                {activeReport.missing_evidence.length === 0 ? (
                  <p style={{ color: "var(--success)", margin: 0 }}>No critical evidence gaps detected.</p>
                ) : (
                  <ul style={{ margin: 0, paddingLeft: 18, color: "var(--warning)", fontSize: "0.85rem" }}>
                    {activeReport.missing_evidence.map((m, idx) => (
                      <li key={idx} style={{ marginBottom: 6 }}>{m}</li>
                    ))}
                  </ul>
                )}
              </div>
            </div>

            <div style={{ display: "grid", gap: 16 }}>
              <div className="card" style={{ marginBottom: 0 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
                  <h3 className="card-title" style={{ margin: 0 }}><CheckCircle2 size={16} /> Competing Failure Hypotheses</h3>
                  <StatusBadge
                    status={activeReport.investigation_confidence_label}
                    tone="info"
                    label={`Confidence ${Math.round(activeReport.investigation_confidence_score * 100)}%`}
                  />
                </div>
                {activeReport.possible_causes.length === 0 ? (
                  <p style={{ color: "var(--text-secondary)", margin: 0 }}>Insufficient abnormal signal to rank specific causes.</p>
                ) : (
                  <div style={{ display: "grid", gap: 10 }}>
                    {activeReport.possible_causes.map((c, idx) => (
                      <div key={idx} style={{ border: "1px solid var(--border)", borderRadius: 8, padding: 12, background: "var(--bg-subtle)" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6, gap: 8 }}>
                          <strong style={{ fontSize: "0.9rem" }}>{c.cause_name}</strong>
                          <div style={{ display: "flex", gap: 6 }}>
                            <StatusBadge status={c.status} />
                            <StatusBadge status="info" tone="info" label={`${Math.round((c.likelihood_score || 0) * 100)}%`} />
                          </div>
                        </div>
                        <ul style={{ margin: 0, paddingLeft: 18, fontSize: "0.82rem", color: "var(--text-secondary)" }}>
                          {(c.supporting_evidence || []).map((ev, eIdx) => (
                            <li key={eIdx}>{ev}</li>
                          ))}
                        </ul>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="card" style={{ marginBottom: 0 }}>
                <h3 className="card-title">Investigation Timeline</h3>
                <Timeline items={timelineItems} />
              </div>
            </div>
          </div>

          <ReportPreview report={activeReport} />

          <GeminiInsightPanel
            task="investigation_report"
            equipmentId={activeReport.equipment_id}
            title="Gemini Structured Investigation Report Narrative"
            buttonLabel="Generate Gemini Report Synthesis"
            extraContext={{ report_id: activeReport.id }}
          />

          {reports.length > 1 && (
            <div className="card" style={{ marginBottom: 0 }}>
              <h3 className="card-title">Saved Investigation Reports ({reports.length})</h3>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                {reports.map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    className={`btn btn-sm ${r.id === activeReport.id ? "btn-primary" : "btn-secondary"}`}
                    onClick={() => setActiveReport(r)}
                  >
                    Report #{r.id} · {r.asset_id || `#${r.equipment_id}`}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
