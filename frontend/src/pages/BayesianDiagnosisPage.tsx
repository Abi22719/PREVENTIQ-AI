import { FormEvent, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { GitMerge, PlusCircle } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import type {
  BayesianDiagnosisSession,
  BayesianNetworkConfig,
  EquipmentListResponse,
  EquipmentSummary,
  FaultDetectionRun,
} from "../types";

export function BayesianDiagnosisPage() {
  const [equipmentList, setEquipmentList] = useState<EquipmentSummary[]>([]);
  const [detRuns, setDetRuns] = useState<FaultDetectionRun[]>([]);
  const [networks, setNetworks] = useState<BayesianNetworkConfig[]>([]);
  const [sessions, setSessions] = useState<BayesianDiagnosisSession[]>([]);
  const [selectedEqId, setSelectedEqId] = useState<number>(0);
  const [selectedDetId, setSelectedDetId] = useState<number>(0);
  const [activeSession, setActiveSession] = useState<BayesianDiagnosisSession | null>(null);

  // Evidence update inputs
  const [evKey, setEvKey] = useState("tech_filter_inspection");
  const [evVal, setEvVal] = useState("dirty_clogged");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadData = async () => {
    try {
      const [eqRes, runRes, netRes, sessRes] = await Promise.all([
        apiRequest<EquipmentListResponse>("/equipment?page_size=50"),
        apiRequest<FaultDetectionRun[]>("/fault-detection/runs"),
        apiRequest<BayesianNetworkConfig[]>("/bayesian/networks"),
        apiRequest<BayesianDiagnosisSession[]>("/bayesian/sessions"),
      ]);
      setEquipmentList(eqRes.items);
      setDetRuns(runRes);
      setNetworks(netRes);
      setSessions(sessRes);
      if (eqRes.items.length > 0 && selectedEqId === 0) setSelectedEqId(eqRes.items[0].id);
      if (sessRes.length > 0 && !activeSession) setActiveSession(sessRes[0]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load Bayesian diagnosis.");
    }
  };

  useEffect(() => {
    void loadData();
  }, []);

  const handleStartSession = async () => {
    if (!selectedEqId) return;
    setError("");
    setNotice("");
    try {
      const sess = await apiRequest<BayesianDiagnosisSession>("/bayesian/sessions", {
        method: "POST",
        body: JSON.stringify({
          equipment_id: selectedEqId,
          detection_run_id: selectedDetId || null,
        }),
      });
      setActiveSession(sess);
      setNotice(`Bayesian diagnosis session #${sess.id} initialized.`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to start session.");
    }
  };

  const handleAddEvidence = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeSession) return;
    setError("");
    setNotice("");
    try {
      const updated = await apiRequest<BayesianDiagnosisSession>(
        `/bayesian/sessions/${activeSession.id}/update`,
        {
          method: "POST",
          body: JSON.stringify({
            evidence_source: "technician_finding",
            evidence_items: { [evKey]: evVal },
          }),
        }
      );
      setActiveSession(updated);
      setNotice(`Updated belief posteriors with evidence ${evKey}=${evVal}.`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Evidence update failed.");
    }
  };

  const chartData = activeSession
    ? Object.entries(activeSession.current_posteriors)
        .map(([hypothesis, likelihood]) => ({
          hypothesis,
          likelihood_pct: Number((likelihood * 100).toFixed(1)),
        }))
        .sort((a, b) => b.likelihood_pct - a.likelihood_pct)
    : [];

  const latestUpdate = activeSession?.updates[activeSession.updates.length - 1];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Bayesian Multi-Hypothesis Diagnosis</h1>
          <p className="page-subtitle">
            Sequentially update competing HVAC fault likelihoods from sensor evidence and technician findings — keeping priors transparent and uncalibrated.
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="card">
        <div className="grid grid-3" style={{ alignItems: "end" }}>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Equipment Asset</label>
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
            <label className="form-label">Optional Detection Run Evidence</label>
            <select
              className="select"
              value={selectedDetId}
              onChange={(e) => setSelectedDetId(Number(e.target.value))}
            >
              <option value={0}>Start from Priors Only</option>
              {detRuns.map((r) => (
                <option key={r.id} value={r.id}>
                  Run #{r.id} ({r.overall_condition})
                </option>
              ))}
            </select>
          </div>
          <div className="flex-row">
            <button className="btn btn-primary" disabled={!selectedEqId} onClick={handleStartSession}>
              <GitMerge size={16} /> Start Bayesian Session
            </button>
            {sessions.length > 0 && (
              <select
                className="select"
                style={{ width: 190 }}
                value={activeSession?.id || ""}
                onChange={(e) => {
                  const found = sessions.find((s) => s.id === Number(e.target.value));
                  if (found) setActiveSession(found);
                }}
              >
                {sessions.map((s) => (
                  <option key={s.id} value={s.id}>
                    Session #{s.id}
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>
      </div>

      {activeSession && (
        <>
          <div className="alert alert-warning">{activeSession.calibration_disclaimer}</div>

          {activeSession.conflicting_evidence_notes.length > 0 && (
            <div className="alert alert-error">
              <strong>Conflicting Evidence Detected:</strong>{" "}
              {activeSession.conflicting_evidence_notes.join(" ")}
            </div>
          )}

          <div className="grid grid-2">
            <div className="card">
              <h2 className="card-title">Relative Hypothesis Likelihoods (%)</h2>
              <div style={{ width: "100%", height: 270 }}>
                <ResponsiveContainer>
                  <BarChart data={chartData} layout="vertical" margin={{ left: 45 }}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis type="number" domain={[0, 100]} />
                    <YAxis type="category" dataKey="hypothesis" width={155} />
                    <Tooltip />
                    <Bar dataKey="likelihood_pct" fill="#0284c7" name="Relative Likelihood %" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <h2 className="card-title">Add New Evidence / Technician Finding</h2>
              <form onSubmit={handleAddEvidence}>
                <div className="form-group">
                  <label className="form-label">Observation / Evidence Variable</label>
                  <select
                    className="select"
                    value={evKey}
                    onChange={(e) => {
                      const k = e.target.value;
                      setEvKey(k);
                      if (k === "tech_filter_inspection") setEvVal("dirty_clogged");
                      else if (k === "tech_damper_check") setEvVal("stuck_or_disconnected");
                      else if (k === "tech_belt_bearing_check") setEvVal("worn_or_loose");
                      else setEvVal("high");
                    }}
                  >
                    <option value="tech_filter_inspection">Technician Filter Inspection</option>
                    <option value="tech_damper_check">Technician Damper Linkage Check</option>
                    <option value="tech_belt_bearing_check">Technician Belt/Bearing Check</option>
                    <option value="static_pressure">Static Pressure</option>
                    <option value="airflow">Airflow</option>
                    <option value="vibration">Fan Vibration</option>
                    <option value="supply_temperature">Supply Temperature</option>
                    <option value="valve_command">CHW Valve Command</option>
                  </select>
                </div>
                <div className="form-group">
                  <label className="form-label">Observed State</label>
                  <select className="select" value={evVal} onChange={(e) => setEvVal(e.target.value)}>
                    {evKey === "tech_filter_inspection" && (
                      <>
                        <option value="dirty_clogged">dirty_clogged</option>
                        <option value="clean">clean</option>
                      </>
                    )}
                    {evKey === "tech_damper_check" && (
                      <>
                        <option value="stuck_or_disconnected">stuck_or_disconnected</option>
                        <option value="moves_freely">moves_freely</option>
                      </>
                    )}
                    {evKey === "tech_belt_bearing_check" && (
                      <>
                        <option value="worn_or_loose">worn_or_loose</option>
                        <option value="healthy">healthy</option>
                      </>
                    )}
                    {!evKey.startsWith("tech_") && (
                      <>
                        <option value="high">high</option>
                        <option value="low">low</option>
                        <option value="normal">normal</option>
                        <option value="saturated_high">saturated_high</option>
                        <option value="implausible_spike">implausible_spike</option>
                      </>
                    )}
                  </select>
                </div>
                <button type="submit" className="btn btn-primary">
                  <PlusCircle size={15} /> Update Belief Posteriors
                </button>
              </form>

              <div style={{ marginTop: 14, fontSize: "0.84rem", color: "#475569" }}>
                <strong>Active Evidence:</strong>{" "}
                {Object.keys(activeSession.evidence_summary).length > 0
                  ? Object.entries(activeSession.evidence_summary)
                      .map(([k, v]) => `${k}=${v}`)
                      .join(", ")
                  : "None yet"}
                {activeSession.missing_evidence_notes.length > 0 && (
                  <div style={{ marginTop: 6, color: "#64748b" }}>
                    <strong>Missing/Skipped:</strong> {activeSession.missing_evidence_notes.slice(0, 3).join(" | ")}
                  </div>
                )}
              </div>
            </div>
          </div>

          {latestUpdate && (
            <div className="card table-wrap">
              <h2 className="card-title">
                Latest Step #{latestUpdate.step_number} — Why Hypotheses Shifted
              </h2>
              <table>
                <thead>
                  <tr>
                    <th>Hypothesis</th>
                    <th>Prior</th>
                    <th>Posterior</th>
                    <th>Delta</th>
                    <th>Explanation</th>
                  </tr>
                </thead>
                <tbody>
                  {latestUpdate.hypothesis_explanations.map((ex) => (
                    <tr key={ex.hypothesis}>
                      <td style={{ fontWeight: 600 }}>{ex.hypothesis}</td>
                      <td>{(ex.prior * 100).toFixed(1)}%</td>
                      <td>{(ex.posterior * 100).toFixed(1)}%</td>
                      <td>
                        <span
                          className={`badge ${
                            ex.delta > 0 ? "badge-success" : ex.delta < 0 ? "badge-danger" : "badge-neutral"
                          }`}
                        >
                          {ex.delta >= 0 ? "+" : ""}
                          {(ex.delta * 100).toFixed(1)}%
                        </span>
                      </td>
                      <td style={{ fontSize: "0.82rem" }}>{ex.reasons.join("; ")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}

      {networks.length > 0 && (
        <div className="card">
          <h2 className="card-title">Configured Bayesian Network: {networks[0].name}</h2>
          <p style={{ fontSize: "0.85rem", color: "#475569" }}>{networks[0].prior_source_note}</p>
        </div>
      )}
    </div>
  );
}
