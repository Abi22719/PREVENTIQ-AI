import { useEffect, useState } from "react";
import { Check, GitBranch, X } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import type {
  CausalInvestigation,
  CausalRule,
  EquipmentListResponse,
  EquipmentSummary,
} from "../types";

export function CausalInvestigationPage() {
  const [equipmentList, setEquipmentList] = useState<EquipmentSummary[]>([]);
  const [selectedEquipmentId, setSelectedEquipmentId] = useState<number>(0);
  const [investigations, setInvestigations] = useState<CausalInvestigation[]>([]);
  const [activeInv, setActiveInv] = useState<CausalInvestigation | null>(null);
  const [rules, setRules] = useState<CausalRule[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadData = async () => {
    try {
      const [eqRes, invList, ruleList] = await Promise.all([
        apiRequest<EquipmentListResponse>("/equipment?page_size=50"),
        apiRequest<CausalInvestigation[]>("/causal/investigations"),
        apiRequest<CausalRule[]>("/causal/rules"),
      ]);
      setEquipmentList(eqRes.items);
      if (eqRes.items.length > 0 && selectedEquipmentId === 0) setSelectedEquipmentId(eqRes.items[0].id);
      setInvestigations(invList);
      setRules(ruleList);
      if (invList.length > 0 && !activeInv) setActiveInv(invList[0]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load causal investigations.");
    }
  };

  useEffect(() => {
    void loadData();
  }, []);

  const handleRunInvestigation = async () => {
    if (!selectedEquipmentId) return;
    setError("");
    setNotice("");
    try {
      const inv = await apiRequest<CausalInvestigation>("/causal/investigate", {
        method: "POST",
        body: JSON.stringify({ equipment_id: selectedEquipmentId }),
      });
      setActiveInv(inv);
      setNotice(`Causal investigation #${inv.id} generated ${inv.hypotheses.length} competing hypotheses.`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Causal investigation failed.");
    }
  };

  const handleReviewHypothesis = async (
    hypId: number,
    statusValue: "confirmed" | "rejected"
  ) => {
    setError("");
    setNotice("");
    try {
      await apiRequest(`/causal/hypotheses/${hypId}/review`, {
        method: "POST",
        body: JSON.stringify({
          technician_status: statusValue,
          technician_comment: `Technician marked hypothesis as ${statusValue}.`,
        }),
      });
      setNotice(`Hypothesis #${hypId} marked as ${statusValue}.`);
      if (activeInv) {
        const refreshed = await apiRequest<CausalInvestigation>(
          `/causal/investigations/${activeInv.id}`
        );
        setActiveInv(refreshed);
      }
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to submit review.");
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Causal Failure Investigation</h1>
          <p className="page-subtitle">
            Rule-based engineering investigation generating competing root-cause hypotheses across filters, fans, coils, dampers, valves, and sensors.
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
          <div>
            <button className="btn btn-primary" disabled={!selectedEquipmentId} onClick={handleRunInvestigation}>
              <GitBranch size={16} /> Investigate Competing Causes
            </button>
          </div>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Previous Investigations</label>
            <select
              className="select"
              value={activeInv?.id || ""}
              onChange={(e) => {
                const found = investigations.find((i) => i.id === Number(e.target.value));
                if (found) setActiveInv(found);
              }}
            >
              {investigations.map((inv) => (
                <option key={inv.id} value={inv.id}>
                  #{inv.id} — {inv.trigger_summary}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {activeInv && (
        <>
          <div className="alert alert-warning">{activeInv.non_causal_notice}</div>

          {activeInv.hypotheses.map((h) => (
            <div key={h.id} className="card">
              <div className="flex-row" style={{ justifyContent: "space-between", marginBottom: 8 }}>
                <div>
                  <span className="badge badge-info" style={{ marginRight: 8 }}>
                    Rank #{h.rank} • {h.component_type}
                  </span>
                  <strong style={{ fontSize: "1.02rem" }}>{h.hypothesis_title}</strong>
                </div>
                <div className="flex-row">
                  <span className="badge badge-neutral">
                    Plausibility: {(h.plausibility_score * 100).toFixed(0)}%
                  </span>
                  <span
                    className={`badge ${
                      h.technician_status === "confirmed"
                        ? "badge-success"
                        : h.technician_status === "rejected"
                        ? "badge-danger"
                        : "badge-warning"
                    }`}
                  >
                    {h.technician_status}
                  </span>
                </div>
              </div>

              <div className="grid grid-2">
                <div>
                  <strong style={{ fontSize: "0.85rem", color: "#059669" }}>Supporting Evidence:</strong>
                  <ul style={{ fontSize: "0.84rem", margin: "4px 0 10px", paddingLeft: 18 }}>
                    {h.supporting_evidence.map((s, i) => (
                      <li key={i}>{s}</li>
                    ))}
                  </ul>
                  {h.contradicting_evidence.length > 0 && (
                    <>
                      <strong style={{ fontSize: "0.85rem", color: "#dc2626" }}>Contradicting Evidence:</strong>
                      <ul style={{ fontSize: "0.84rem", margin: "4px 0 10px", paddingLeft: 18 }}>
                        {h.contradicting_evidence.map((c, i) => (
                          <li key={i}>{c}</li>
                        ))}
                      </ul>
                    </>
                  )}
                </div>

                <div>
                  <strong style={{ fontSize: "0.85rem" }}>Distinguishing Measurements to Verify:</strong>
                  <ul style={{ fontSize: "0.84rem", margin: "4px 0 10px", paddingLeft: 18 }}>
                    {h.distinguishing_measurements.map((m, i) => (
                      <li key={i}>{m}</li>
                    ))}
                  </ul>
                  <strong style={{ fontSize: "0.85rem", color: "#64748b" }}>Assumptions ({h.rule_code}):</strong>
                  <ul style={{ fontSize: "0.8rem", color: "#64748b", margin: "4px 0", paddingLeft: 18 }}>
                    {h.assumptions.map((a, i) => (
                      <li key={i}>{a}</li>
                    ))}
                  </ul>
                </div>
              </div>

              <div className="flex-row" style={{ marginTop: 10 }}>
                <button
                  className="btn btn-secondary btn-sm"
                  onClick={() => void handleReviewHypothesis(h.id, "confirmed")}
                >
                  <Check size={14} /> Confirm Hypothesis
                </button>
                <button
                  className="btn btn-secondary btn-sm"
                  onClick={() => void handleReviewHypothesis(h.id, "rejected")}
                >
                  <X size={14} /> Reject Hypothesis
                </button>
              </div>
            </div>
          ))}
        </>
      )}

      <div className="card table-wrap">
        <h2 className="card-title">Configured Engineering Rules ({rules.length})</h2>
        <table>
          <thead>
            <tr>
              <th>Code</th>
              <th>Component</th>
              <th>Rule Name</th>
              <th>Hypothesis</th>
            </tr>
          </thead>
          <tbody>
            {rules.map((r) => (
              <tr key={r.id}>
                <td>
                  <code>{r.rule_code}</code>
                </td>
                <td>
                  <span className="badge badge-info">{r.target_component_type}</span>
                </td>
                <td>{r.name}</td>
                <td>{r.fault_hypothesis_title}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
