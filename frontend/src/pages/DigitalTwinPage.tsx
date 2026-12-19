import { FormEvent, useEffect, useState } from "react";
import { RefreshCw, Save } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type {
  EquipmentDigitalTwin,
  EquipmentListResponse,
  EquipmentSummary,
} from "../types";

export function DigitalTwinPage() {
  const { hasRole } = useAuth();
  const canEdit = hasRole("Admin", "Facility Manager");

  const [equipmentList, setEquipmentList] = useState<EquipmentSummary[]>([]);
  const [selectedEqId, setSelectedEqId] = useState<number>(0);
  const [twin, setTwin] = useState<EquipmentDigitalTwin | null>(null);
  const [designAirflow, setDesignAirflow] = useState("20000");
  const [ratedPower, setRatedPower] = useState("15.5");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadTwin = async (eqId: number) => {
    setError("");
    try {
      const data = await apiRequest<EquipmentDigitalTwin>(`/digital-twin/${eqId}`);
      setTwin(data);
      setDesignAirflow(String(data.operating_parameters.design_airflow_cfm ?? 20000));
      setRatedPower(String(data.operating_parameters.rated_power_kw ?? 15.5));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load digital twin.");
    }
  };

  useEffect(() => {
    void (async () => {
      try {
        const res = await apiRequest<EquipmentListResponse>("/equipment?page_size=50");
        setEquipmentList(res.items);
        if (res.items.length > 0) {
          setSelectedEqId(res.items[0].id);
          await loadTwin(res.items[0].id);
        }
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Failed to load assets.");
      }
    })();
  }, []);

  const handleSync = async () => {
    if (!selectedEqId) return;
    setError("");
    setNotice("");
    try {
      const synced = await apiRequest<EquipmentDigitalTwin>(`/digital-twin/${selectedEqId}/sync`, {
        method: "POST",
        body: JSON.stringify({ stale_after_hours: 24 }),
      });
      setTwin(synced);
      setNotice(`Digital Twin synchronized (status: ${synced.sync_status}).`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Synchronization failed.");
    }
  };

  const handleSaveConfig = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedEqId) return;
    setError("");
    setNotice("");
    try {
      const updated = await apiRequest<EquipmentDigitalTwin>(`/digital-twin/${selectedEqId}`, {
        method: "PUT",
        body: JSON.stringify({
          operating_parameters: {
            design_airflow_cfm: Number(designAirflow),
            rated_power_kw: Number(ratedPower),
          },
        }),
      });
      setTwin(updated);
      setNotice("Digital Twin operating parameters updated.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Update failed.");
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Equipment Digital Twin</h1>
          <p className="page-subtitle">
            Virtual asset representation separating measured telemetry, engineering estimates, and steady-state simulated baselines.
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="card">
        <div className="flex-row" style={{ justifyContent: "space-between" }}>
          <div className="flex-row" style={{ flex: 1 }}>
            <select
              className="select"
              style={{ maxWidth: 340 }}
              value={selectedEqId}
              onChange={(e) => {
                const id = Number(e.target.value);
                setSelectedEqId(id);
                void loadTwin(id);
              }}
            >
              {equipmentList.map((eq) => (
                <option key={eq.id} value={eq.id}>
                  {eq.asset_id} — {eq.name}
                </option>
              ))}
            </select>
            <button className="btn btn-primary" onClick={handleSync}>
              <RefreshCw size={15} /> Synchronize Sensor Data
            </button>
          </div>
          {twin && (
            <div className="flex-row">
              <span className="badge badge-info">{twin.template_name}</span>
              <span
                className={`badge ${
                  twin.sync_status === "synced"
                    ? "badge-success"
                    : twin.sync_status === "stale_out_of_sync"
                    ? "badge-warning"
                    : "badge-danger"
                }`}
              >
                {twin.sync_status}
              </span>
            </div>
          )}
        </div>
      </div>

      {twin && (
        <>
          <div className="alert alert-info">{twin.software_twin_disclaimer}</div>

          {twin.sync_warnings.length > 0 && (
            <div className="alert alert-warning">
              <strong>Sync &amp; Completeness Warnings:</strong>
              <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
                {twin.sync_warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="grid grid-3">
            <div className="card">
              <h2 className="card-title">Measured Values (Telemetry)</h2>
              <div style={{ fontSize: "0.78rem", color: "#64748b", marginBottom: 8 }}>
                Latest Sync: {twin.last_synced_at ? new Date(twin.last_synced_at).toLocaleString() : "Never"}
              </div>
              {Object.entries(twin.measured_values).map(([k, v]) => (
                <div key={k} style={{ padding: "6px 0", borderBottom: "1px solid #e2e8f0", fontSize: "0.86rem" }}>
                  <strong>{k}</strong>: {v.value} {v.unit}
                </div>
              ))}
              {Object.keys(twin.measured_values).length === 0 && (
                <p style={{ color: "#64748b", fontSize: "0.85rem" }}>No measured telemetry synchronized.</p>
              )}
            </div>

            <div className="card">
              <h2 className="card-title">Estimated Values (Derived)</h2>
              {Object.entries(twin.estimated_values).map(([k, v]) => (
                <div key={k} style={{ padding: "6px 0", borderBottom: "1px solid #e2e8f0", fontSize: "0.86rem" }}>
                  <strong>{k}</strong>: {v ?? "N/A"}
                </div>
              ))}
              {Object.keys(twin.estimated_values).length === 0 && (
                <p style={{ color: "#64748b", fontSize: "0.85rem" }}>Synchronize telemetry to compute estimates.</p>
              )}
            </div>

            <div className="card">
              <h2 className="card-title">Simulated Values (Baseline Model)</h2>
              {Object.entries(twin.simulated_values).map(([k, v]) => (
                <div key={k} style={{ padding: "6px 0", borderBottom: "1px solid #e2e8f0", fontSize: "0.86rem" }}>
                  <strong>{k}</strong>: {v ?? "N/A"}
                </div>
              ))}
              {Object.keys(twin.simulated_values).length === 0 && (
                <p style={{ color: "#64748b", fontSize: "0.85rem" }}>Synchronize telemetry to compute simulated baseline.</p>
              )}
            </div>
          </div>

          <div className="grid grid-2">
            <div className="card table-wrap">
              <h2 className="card-title">Twin Components &amp; Relationships</h2>
              <table>
                <thead>
                  <tr>
                    <th>Component</th>
                    <th>Type</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {twin.component_states.map((c) => (
                    <tr key={c.component_id}>
                      <td style={{ fontWeight: 600 }}>{c.name}</td>
                      <td>{c.component_type}</td>
                      <td>
                        <span className="badge badge-info">{c.status}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {canEdit && (
              <div className="card">
                <h2 className="card-title">Configure Twin Operating Parameters</h2>
                <form onSubmit={handleSaveConfig}>
                  <div className="form-group">
                    <label className="form-label">Design Airflow (CFM)</label>
                    <input
                      type="number"
                      className="input"
                      value={designAirflow}
                      onChange={(e) => setDesignAirflow(e.target.value)}
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label">Rated Supply Fan Power (kW)</label>
                    <input
                      type="number"
                      step="0.1"
                      className="input"
                      value={ratedPower}
                      onChange={(e) => setRatedPower(e.target.value)}
                    />
                  </div>
                  <button type="submit" className="btn btn-secondary">
                    <Save size={15} /> Save Twin Config
                  </button>
                </form>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
