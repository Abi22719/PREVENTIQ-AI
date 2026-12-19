import { FormEvent, useEffect, useState } from "react";
import { CheckCircle, RefreshCw, RotateCcw, ShieldCheck } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type {
  ContinuousLearningDashboard,
  EquipmentListResponse,
  EquipmentSummary,
  MaintenanceOutcomeFeedback,
  ModelRetrainingRun,
} from "../types";

export function ContinuousLearningPage() {
  const { hasRole } = useAuth();
  const canVerify = hasRole("Admin", "Facility Manager");
  const isAdmin = hasRole("Admin");

  const [dashboard, setDashboard] = useState<ContinuousLearningDashboard | null>(null);
  const [equipmentList, setEquipmentList] = useState<EquipmentSummary[]>([]);
  const [feedbackList, setFeedbackList] = useState<MaintenanceOutcomeFeedback[]>([]);
  const [retrainRuns, setRetrainRuns] = useState<ModelRetrainingRun[]>([]);

  // Feedback submission state
  const [eqId, setEqId] = useState(0);
  const [decision, setDecision] = useState<"accepted" | "rejected" | "postponed">("accepted");
  const [origPred, setOrigPred] = useState("filter_restriction");
  const [confFault, setConfFault] = useState("filter_restriction");
  const [actionTaken, setActionTaken] = useState("Replaced MERV-13 filter bank");
  const [beforePressure, setBeforePressure] = useState("420");
  const [afterPressure, setAfterPressure] = useState("312");

  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadAll = async () => {
    try {
      const [dash, eqRes, fbRes, retRes] = await Promise.all([
        apiRequest<ContinuousLearningDashboard>("/learning/dashboard"),
        apiRequest<EquipmentListResponse>("/equipment?page_size=50"),
        apiRequest<MaintenanceOutcomeFeedback[]>("/learning/feedback"),
        apiRequest<ModelRetrainingRun[]>("/learning/retrain"),
      ]);
      setDashboard(dash);
      setEquipmentList(eqRes.items);
      setFeedbackList(fbRes);
      setRetrainRuns(retRes);
      if (eqRes.items.length > 0 && eqId === 0) setEqId(eqRes.items[0].id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load continuous learning dashboard.");
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  const handleSubmitFeedback = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      await apiRequest("/learning/feedback", {
        method: "POST",
        body: JSON.stringify({
          equipment_id: eqId,
          recommendation_decision: decision,
          original_predicted_fault: origPred,
          technician_confirmed_fault: confFault,
          maintenance_action_taken: actionTaken,
          replaced_components: ["filter"],
          before_readings: { static_pressure_pa: Number(beforePressure) },
          after_readings: { static_pressure_pa: Number(afterPressure) },
          outcome_status: "auto",
        }),
      });
      setNotice("Outcome feedback recorded (pending ground-truth verification before model training use).");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Feedback submission failed.");
    }
  };

  const handleVerifyGroundTruth = async (fb: MaintenanceOutcomeFeedback) => {
    setError("");
    setNotice("");
    try {
      await apiRequest(`/learning/feedback/${fb.id}/verify`, {
        method: "POST",
        body: JSON.stringify({
          verified_fault_label: fb.technician_confirmed_fault || "filter_restriction",
        }),
      });
      setNotice(`Feedback #${fb.id} verified as ground truth.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Verification failed.");
    }
  };

  const handleRetrain = async () => {
    setError("");
    setNotice("");
    try {
      const run = await apiRequest<ModelRetrainingRun>("/learning/retrain", {
        method: "POST",
        body: JSON.stringify({
          trigger_reason: "Controlled retraining from verified maintenance outcomes",
        }),
      });
      setNotice(
        `Candidate model evaluated (F1=${run.evaluation_metrics.f1_weighted}). Awaiting Admin approval to deploy.`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Retraining failed.");
    }
  };

  const handleAdminDeploy = async (runId: number, act: "deploy" | "reject") => {
    setError("");
    setNotice("");
    try {
      await apiRequest(`/learning/retrain/${runId}/decision`, {
        method: "POST",
        body: JSON.stringify({ decision: act, admin_notes: `Admin ${act}ed candidate model.` }),
      });
      setNotice(`Retraining run #${runId} ${act}ed.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Deployment decision failed.");
    }
  };

  const handleRollback = async (runId: number) => {
    setError("");
    setNotice("");
    try {
      await apiRequest(`/learning/retrain/${runId}/rollback?notes=Admin+rollback`, {
        method: "POST",
      });
      setNotice(`Retraining run #${runId} rolled back to previous active model.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Rollback failed.");
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Outcome Verification &amp; Continuous Learning</h1>
          <p className="page-subtitle">
            Verify maintenance outcomes before/after service, separate unverified notes from verified ground truth, and govern model retraining with Admin approval &amp; rollback.
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      {dashboard && (
        <>
          <div className="alert alert-info">{dashboard.ground_truth_policy_note}</div>
          <div className="grid grid-4" style={{ marginBottom: 18 }}>
            <div className="kpi-card">
              <div className="kpi-label">Verified / Total Feedback</div>
              <div className="kpi-value">
                {dashboard.verified_ground_truth_count} / {dashboard.total_feedback_records}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Confirmed Diagnosis Rate</div>
              <div className="kpi-value">
                {dashboard.sufficient_labels_for_rates && dashboard.confirmed_diagnosis_rate != null
                  ? `${(dashboard.confirmed_diagnosis_rate * 100).toFixed(1)}%`
                  : "Insufficient Labels"}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">False Alarm / Missed</div>
              <div className="kpi-value" style={{ fontSize: "1.15rem" }}>
                {dashboard.sufficient_labels_for_rates
                  ? `${((dashboard.false_alarm_rate || 0) * 100).toFixed(1)}% / ${((dashboard.missed_detection_rate || 0) * 100).toFixed(1)}%`
                  : "Needs >=3 Verified"}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Active Classifier</div>
              <div className="kpi-value" style={{ fontSize: "0.95rem" }}>
                {dashboard.active_classifier_version || "None"}
              </div>
            </div>
          </div>
        </>
      )}

      <div className="grid grid-2">
        <div className="card">
          <h2 className="card-title">Record Maintenance Outcome &amp; Before/After Readings</h2>
          <form onSubmit={handleSubmitFeedback}>
            <div className="grid grid-2" style={{ gap: 10 }}>
              <div className="form-group">
                <label className="form-label">Equipment</label>
                <select className="select" value={eqId} onChange={(e) => setEqId(Number(e.target.value))}>
                  {equipmentList.map((eq) => (
                    <option key={eq.id} value={eq.id}>
                      {eq.asset_id} — {eq.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">Recommendation Decision</label>
                <select
                  className="select"
                  value={decision}
                  onChange={(e) =>
                    setDecision(e.target.value as "accepted" | "rejected" | "postponed")
                  }
                >
                  <option value="accepted">accepted</option>
                  <option value="rejected">rejected</option>
                  <option value="postponed">postponed</option>
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">Original Prediction</label>
                <input className="input" value={origPred} onChange={(e) => setOrigPred(e.target.value)} />
              </div>
              <div className="form-group">
                <label className="form-label">Technician Finding</label>
                <input className="input" value={confFault} onChange={(e) => setConfFault(e.target.value)} />
              </div>
              <div className="form-group">
                <label className="form-label">Before Static Pressure (Pa)</label>
                <input
                  type="number"
                  className="input"
                  value={beforePressure}
                  onChange={(e) => setBeforePressure(e.target.value)}
                />
              </div>
              <div className="form-group">
                <label className="form-label">After Static Pressure (Pa)</label>
                <input
                  type="number"
                  className="input"
                  value={afterPressure}
                  onChange={(e) => setAfterPressure(e.target.value)}
                />
              </div>
            </div>
            <div className="form-group">
              <label className="form-label">Maintenance Action Taken</label>
              <input
                className="input"
                value={actionTaken}
                onChange={(e) => setActionTaken(e.target.value)}
              />
            </div>
            <button type="submit" className="btn btn-primary">
              <CheckCircle size={15} /> Submit Outcome Feedback
            </button>
          </form>
        </div>

        <div className="card">
          <div className="flex-row" style={{ justifyContent: "space-between", marginBottom: 10 }}>
            <h2 className="card-title" style={{ margin: 0 }}>
              Controlled Model Retraining &amp; Governance
            </h2>
            {canVerify && (
              <button className="btn btn-primary btn-sm" onClick={handleRetrain}>
                <RefreshCw size={14} /> Train Candidate Model
              </button>
            )}
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Run</th>
                  <th>Verified Used</th>
                  <th>Holdout F1</th>
                  <th>Status</th>
                  {isAdmin && <th>Admin Governance</th>}
                </tr>
              </thead>
              <tbody>
                {retrainRuns.map((r) => (
                  <tr key={r.id}>
                    <td>#{r.id}</td>
                    <td>{r.verified_feedback_count_used}</td>
                    <td>
                      {String(r.evaluation_metrics.f1_weighted ?? "N/A")}{" "}
                      {r.evaluation_passed ? "✓" : "✗"}
                    </td>
                    <td>
                      <span
                        className={`badge ${
                          r.deployment_status === "deployed"
                            ? "badge-success"
                            : r.deployment_status === "awaiting_admin_approval"
                            ? "badge-warning"
                            : "badge-neutral"
                        }`}
                      >
                        {r.deployment_status}
                      </span>
                    </td>
                    {isAdmin && (
                      <td>
                        <div className="flex-row">
                          {r.deployment_status === "awaiting_admin_approval" && (
                            <>
                              <button
                                className="btn btn-primary btn-sm"
                                onClick={() => void handleAdminDeploy(r.id, "deploy")}
                              >
                                <ShieldCheck size={13} /> Deploy
                              </button>
                              <button
                                className="btn btn-secondary btn-sm"
                                onClick={() => void handleAdminDeploy(r.id, "reject")}
                              >
                                Reject
                              </button>
                            </>
                          )}
                          {r.deployment_status === "deployed" && (
                            <button
                              className="btn btn-danger btn-sm"
                              onClick={() => void handleRollback(r.id)}
                            >
                              <RotateCcw size={13} /> Rollback
                            </button>
                          )}
                        </div>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div className="card table-wrap">
        <h2 className="card-title">Outcome Feedback &amp; Ground-Truth Verification Queue</h2>
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Decision</th>
              <th>Predicted vs Finding</th>
              <th>Outcome Status</th>
              <th>Ground Truth?</th>
              {canVerify && <th>Verify</th>}
            </tr>
          </thead>
          <tbody>
            {feedbackList.map((f) => (
              <tr key={f.id}>
                <td>#{f.id}</td>
                <td>{f.recommendation_decision}</td>
                <td>
                  {f.original_predicted_fault || "—"} → {f.technician_confirmed_fault || "—"}
                </td>
                <td>
                  <span
                    className={`badge ${
                      f.outcome_status === "improved"
                        ? "badge-success"
                        : f.outcome_status === "returned"
                        ? "badge-danger"
                        : "badge-warning"
                    }`}
                  >
                    {f.outcome_status}
                  </span>
                </td>
                <td>
                  {f.is_ground_truth_verified ? (
                    <span className="badge badge-success">Verified Ground Truth</span>
                  ) : (
                    <span className="badge badge-neutral">Unverified Feedback</span>
                  )}
                </td>
                {canVerify && (
                  <td>
                    {!f.is_ground_truth_verified && (
                      <button
                        className="btn btn-secondary btn-sm"
                        onClick={() => void handleVerifyGroundTruth(f)}
                      >
                        Verify Label
                      </button>
                    )}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
