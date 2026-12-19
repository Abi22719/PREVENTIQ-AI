import { FormEvent, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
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
import { Check, Scale, ShieldAlert, X } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type {
  EquipmentListResponse,
  EquipmentSummary,
  MaintenanceOptimizationRun,
} from "../types";

export function MaintenanceOptimizerPage() {
  const { hasRole } = useAuth();
  const canApprove = hasRole("Admin", "Facility Manager");
  const navigate = useNavigate();

  const [equipmentList, setEquipmentList] = useState<EquipmentSummary[]>([]);
  const [runs, setRuns] = useState<MaintenanceOptimizationRun[]>([]);
  const [selectedEqId, setSelectedEqId] = useState<number>(0);
  const [criticality, setCriticality] = useState<"low" | "medium" | "high" | "critical">("high");
  const [budgetLimit, setBudgetLimit] = useState(2500);
  const [maxHours, setMaxHours] = useState(8);
  const [wCost, setWCost] = useState(0.25);
  const [wDowntime, setWDowntime] = useState(0.20);
  const [wEnergy, setWEnergy] = useState(0.25);
  const [wRisk, setWRisk] = useState(0.30);
  const [activeRun, setActiveRun] = useState<MaintenanceOptimizationRun | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadData = async () => {
    try {
      const [eqRes, runRes] = await Promise.all([
        apiRequest<EquipmentListResponse>("/equipment?page_size=50"),
        apiRequest<MaintenanceOptimizationRun[]>("/optimizer/runs"),
      ]);
      setEquipmentList(eqRes.items);
      if (eqRes.items.length > 0 && selectedEqId === 0) setSelectedEqId(eqRes.items[0].id);
      setRuns(runRes);
      if (runRes.length > 0 && !activeRun) setActiveRun(runRes[0]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load optimizer.");
    }
  };

  useEffect(() => {
    void loadData();
  }, []);

  const handleRunOptimizer = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedEqId) return;
    setError("");
    setNotice("");
    try {
      const run = await apiRequest<MaintenanceOptimizationRun>("/optimizer/run", {
        method: "POST",
        body: JSON.stringify({
          equipment_id: selectedEqId,
          equipment_criticality: criticality,
          budget_limit_usd: budgetLimit,
          max_technician_hours: maxHours,
          weights: {
            cost: wCost,
            downtime: wDowntime,
            energy: wEnergy,
            risk: wRisk,
          },
        }),
      });
      setActiveRun(run);
      setNotice(`OR-Tools optimization #${run.id} completed — top recommendation: ${run.recommended_option_code}.`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Optimization failed.");
    }
  };

  const handleApprove = async (decision: "approved" | "rejected", optionCode?: string) => {
    if (!activeRun) return;
    setError("");
    setNotice("");
    try {
      const updated = await apiRequest<MaintenanceOptimizationRun>(
        `/optimizer/runs/${activeRun.id}/approve`,
        {
          method: "POST",
          body: JSON.stringify({
            decision,
            selected_option_code: optionCode || activeRun.recommended_option_code,
          }),
        }
      );
      setActiveRun(updated);
      setNotice(`Optimization plan #${updated.id} ${decision}.`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Approval failed.");
    }
  };

  const handleCreateWorkOrder = async () => {
    if (!activeRun || activeRun.approval_status !== "approved") return;
    const chosen = activeRun.options.find((o) => o.option_code === activeRun.approved_option_code);
    try {
      await apiRequest("/operations/work-orders", {
        method: "POST",
        body: JSON.stringify({
          equipment_id: activeRun.equipment_id,
          optimization_run_id: activeRun.id,
          suspected_issue: `Approved optimizer action: ${chosen?.title || activeRun.approved_option_code}`,
          recommended_action: chosen?.ranking_explanation || "Execute approved maintenance option.",
          priority: activeRun.equipment_criticality,
          due_date: new Date(Date.now() + 3 * 86400000).toISOString().slice(0, 10),
        }),
      });
      navigate("/operations");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Work order creation failed.");
    }
  };

  const chartData =
    activeRun?.options.map((o) => ({
      option: o.option_code.replace(/_/g, " "),
      cost_usd: o.estimated_cost_usd,
      residual_risk: o.estimated_residual_risk,
    })) || [];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Multi-Objective Maintenance Optimizer</h1>
          <p className="page-subtitle">
            OR-Tools decision support balancing cost, downtime, energy, and residual risk under budget &amp; technician constraints — human approval required.
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="card">
        <form onSubmit={handleRunOptimizer}>
          <div className="grid grid-4">
            <div className="form-group">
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
            <div className="form-group">
              <label className="form-label">Criticality</label>
              <select
                className="select"
                value={criticality}
                onChange={(e) =>
                  setCriticality(e.target.value as "low" | "medium" | "high" | "critical")
                }
              >
                <option value="low">low</option>
                <option value="medium">medium</option>
                <option value="high">high</option>
                <option value="critical">critical</option>
              </select>
            </div>
            <div className="form-group">
              <label className="form-label">Budget Limit ($)</label>
              <input
                type="number"
                className="input"
                value={budgetLimit}
                onChange={(e) => setBudgetLimit(Number(e.target.value))}
              />
            </div>
            <div className="form-group">
              <label className="form-label">Max Tech Hours</label>
              <input
                type="number"
                step="0.5"
                className="input"
                value={maxHours}
                onChange={(e) => setMaxHours(Number(e.target.value))}
              />
            </div>
          </div>

          <div className="grid grid-4">
            <div className="form-group">
              <label className="form-label">Weight: Cost ({wCost})</label>
              <input
                type="range"
                min="0"
                max="1"
                step="0.05"
                value={wCost}
                onChange={(e) => setWCost(Number(e.target.value))}
                style={{ width: "100%" }}
              />
            </div>
            <div className="form-group">
              <label className="form-label">Weight: Downtime ({wDowntime})</label>
              <input
                type="range"
                min="0"
                max="1"
                step="0.05"
                value={wDowntime}
                onChange={(e) => setWDowntime(Number(e.target.value))}
                style={{ width: "100%" }}
              />
            </div>
            <div className="form-group">
              <label className="form-label">Weight: Energy ({wEnergy})</label>
              <input
                type="range"
                min="0"
                max="1"
                step="0.05"
                value={wEnergy}
                onChange={(e) => setWEnergy(Number(e.target.value))}
                style={{ width: "100%" }}
              />
            </div>
            <div className="form-group">
              <label className="form-label">Weight: Risk ({wRisk})</label>
              <input
                type="range"
                min="0"
                max="1"
                step="0.05"
                value={wRisk}
                onChange={(e) => setWRisk(Number(e.target.value))}
                style={{ width: "100%" }}
              />
            </div>
          </div>

          <div className="flex-row" style={{ justifyContent: "space-between" }}>
            <button type="submit" className="btn btn-primary">
              <Scale size={16} /> Optimize Maintenance Options (OR-Tools)
            </button>
            {runs.length > 0 && (
              <select
                className="select"
                style={{ width: 280 }}
                value={activeRun?.id || ""}
                onChange={(e) => {
                  const found = runs.find((r) => r.id === Number(e.target.value));
                  if (found) setActiveRun(found);
                }}
              >
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    Run #{r.id} — {r.recommended_option_code} ({r.approval_status})
                  </option>
                ))}
              </select>
            )}
          </div>
        </form>
      </div>

      {activeRun && (
        <>
          <div className="alert alert-warning">
            <ShieldAlert size={15} style={{ verticalAlign: "middle", marginRight: 6 }} />
            {activeRun.safety_notice}
          </div>

          <div className="card">
            <div className="flex-row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
              <div>
                <strong>Solver:</strong> {activeRun.solver_used} • <strong>Approval Status:</strong>{" "}
                <span
                  className={`badge ${
                    activeRun.approval_status === "approved"
                      ? "badge-success"
                      : activeRun.approval_status === "rejected"
                      ? "badge-danger"
                      : "badge-warning"
                  }`}
                >
                  {activeRun.approval_status}
                </span>
              </div>
              <div className="flex-row">
                {canApprove && activeRun.approval_status === "pending_human_approval" && (
                  <>
                    <button
                      className="btn btn-primary btn-sm"
                      onClick={() => void handleApprove("approved")}
                    >
                      <Check size={14} /> Approve Recommended Plan
                    </button>
                    <button
                      className="btn btn-danger btn-sm"
                      onClick={() => void handleApprove("rejected")}
                    >
                      <X size={14} /> Reject Plan
                    </button>
                  </>
                )}
                {canApprove && activeRun.approval_status === "approved" && (
                  <button className="btn btn-secondary btn-sm" onClick={handleCreateWorkOrder}>
                    Create Work Order in Module 17 →
                  </button>
                )}
              </div>
            </div>

            <div style={{ width: "100%", height: 240 }}>
              <ResponsiveContainer>
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="option" />
                  <YAxis />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="cost_usd" fill="#0284c7" name="Est. Cost ($)" />
                  <Bar dataKey="residual_risk" fill="#dc2626" name="Est. Residual Risk" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="card table-wrap">
            <h2 className="card-title">Ranked Maintenance Options (Estimates &amp; Explanations)</h2>
            <table>
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>Option</th>
                  <th>Est. Cost</th>
                  <th>Downtime / Tech Hrs</th>
                  <th>Est. Energy</th>
                  <th>Residual Risk</th>
                  <th>Feasible?</th>
                  <th>Why Ranked Here</th>
                </tr>
              </thead>
              <tbody>
                {activeRun.options.map((o) => (
                  <tr
                    key={o.id}
                    style={{ background: o.is_solver_optimal ? "#f0fdf4" : undefined }}
                  >
                    <td>
                      <strong>#{o.rank}</strong>
                    </td>
                    <td style={{ fontWeight: 600 }}>
                      {o.title}
                      {o.is_solver_optimal && (
                        <span className="badge badge-success" style={{ marginLeft: 6 }}>
                          Recommended
                        </span>
                      )}
                    </td>
                    <td>${o.estimated_cost_usd}</td>
                    <td>
                      {o.estimated_downtime_hours}h / {o.required_technician_hours}h
                    </td>
                    <td>{o.estimated_energy_kwh} kWh</td>
                    <td>{o.estimated_residual_risk}</td>
                    <td>
                      {o.feasible_under_constraints ? (
                        <span className="badge badge-success">Yes</span>
                      ) : (
                        <span className="badge badge-danger">No</span>
                      )}
                    </td>
                    <td style={{ fontSize: "0.81rem", color: "#475569" }}>{o.ranking_explanation}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
