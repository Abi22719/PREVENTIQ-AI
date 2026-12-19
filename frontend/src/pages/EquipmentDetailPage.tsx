import { FormEvent, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Archive, ArrowLeft, Plus, RotateCcw, Wrench } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { statusBadgeClass } from "./EquipmentListPage";
import type {
  ComponentStatus,
  ComponentType,
  EquipmentDetail,
  OperatingStatus,
} from "../types";

const COMPONENT_TYPES: ComponentType[] = [
  "filter",
  "coil",
  "damper",
  "fan",
  "valve",
  "sensor",
];

export function EquipmentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { hasRole } = useAuth();
  const canManage = hasRole("Admin", "Facility Manager");

  const [equipment, setEquipment] = useState<EquipmentDetail | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Edit asset state
  const [editing, setEditing] = useState(false);
  const [editName, setEditName] = useState("");
  const [editLocation, setEditLocation] = useState("");
  const [editStatus, setEditStatus] = useState<OperatingStatus>("operational");

  // Component add form
  const [compName, setCompName] = useState("");
  const [compType, setCompType] = useState<ComponentType>("filter");
  const [compMfg, setCompMfg] = useState("");
  const [compStatus, setCompStatus] = useState<ComponentStatus>("healthy");

  // Maintenance log form
  const [maintTitle, setMaintTitle] = useState("");
  const [maintType, setMaintType] = useState<"preventive" | "corrective" | "inspection" | "calibration">("preventive");
  const [maintDesc, setMaintDesc] = useState("");

  const loadDetail = async () => {
    if (!id) return;
    setError("");
    try {
      const detail = await apiRequest<EquipmentDetail>(`/equipment/${id}`);
      setEquipment(detail);
      setEditName(detail.name);
      setEditLocation(detail.location);
      setEditStatus(detail.operating_status);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load equipment detail.");
    }
  };

  useEffect(() => {
    void loadDetail();
  }, [id]);

  const handleSaveEdit = async (e: FormEvent) => {
    e.preventDefault();
    if (!id) return;
    try {
      await apiRequest(`/equipment/${id}`, {
        method: "PUT",
        body: JSON.stringify({
          name: editName,
          location: editLocation,
          operating_status: editStatus,
        }),
      });
      setEditing(false);
      setNotice("Equipment details updated.");
      await loadDetail();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update equipment.");
    }
  };

  const handleArchiveToggle = async () => {
    if (!equipment) return;
    try {
      const endpoint = equipment.is_archived
        ? `/equipment/${equipment.id}/restore`
        : `/equipment/${equipment.id}/archive`;
      await apiRequest(endpoint, { method: "POST" });
      setNotice(equipment.is_archived ? "Equipment restored." : "Equipment archived.");
      await loadDetail();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Action failed.");
    }
  };

  const handleAddComponent = async (e: FormEvent) => {
    e.preventDefault();
    if (!id) return;
    try {
      await apiRequest(`/equipment/${id}/components`, {
        method: "POST",
        body: JSON.stringify({
          name: compName,
          component_type: compType,
          manufacturer: compMfg || undefined,
          status: compStatus,
        }),
      });
      setCompName("");
      setCompMfg("");
      setNotice("Component added.");
      await loadDetail();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add component.");
    }
  };

  const handleUpdateComponentStatus = async (componentId: number, status: ComponentStatus) => {
    if (!id) return;
    try {
      await apiRequest(`/equipment/${id}/components/${componentId}`, {
        method: "PUT",
        body: JSON.stringify({ status }),
      });
      await loadDetail();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update component.");
    }
  };

  const handleAddMaintenance = async (e: FormEvent) => {
    e.preventDefault();
    if (!id) return;
    try {
      await apiRequest(`/equipment/${id}/maintenance`, {
        method: "POST",
        body: JSON.stringify({
          title: maintTitle,
          maintenance_type: maintType,
          description: maintDesc || undefined,
        }),
      });
      setMaintTitle("");
      setMaintDesc("");
      setNotice("Maintenance record logged.");
      await loadDetail();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to log maintenance.");
    }
  };

  if (!equipment) {
    return (
      <div>
        {error ? <div className="alert alert-error">{error}</div> : <p>Loading equipment...</p>}
      </div>
    );
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <Link to="/equipment" className="flex-row" style={{ fontSize: "0.85rem", marginBottom: 6 }}>
            <ArrowLeft size={14} /> Back to Equipment Registry
          </Link>
          <h1 className="page-title">
            {equipment.asset_id} — {equipment.name}
          </h1>
          <p className="page-subtitle">
            {equipment.category} • {equipment.manufacturer} {equipment.model} • {equipment.location}
          </p>
        </div>

        {canManage && (
          <div className="flex-row">
            <button className="btn btn-secondary" onClick={() => setEditing(!editing)}>
              {editing ? "Cancel Edit" : "Edit Asset"}
            </button>
            <button className="btn btn-secondary" onClick={handleArchiveToggle}>
              {equipment.is_archived ? (
                <>
                  <RotateCcw size={15} /> Restore
                </>
              ) : (
                <>
                  <Archive size={15} /> Archive
                </>
              )}
            </button>
          </div>
        )}
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="grid grid-4" style={{ marginBottom: 18 }}>
        <div className="kpi-card">
          <div className="kpi-label">Operating Status</div>
          <div className="kpi-value" style={{ fontSize: "1.2rem" }}>
            <span className={`badge ${statusBadgeClass(equipment.operating_status)}`}>
              {equipment.operating_status}
            </span>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Components Tracked</div>
          <div className="kpi-value">{equipment.components.length}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Latest Data Trust</div>
          <div className="kpi-value">
            {equipment.latest_quality_score != null
              ? `${equipment.latest_quality_score.toFixed(1)} (${equipment.latest_trust_grade})`
              : "N/A"}
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">AI Features Ready</div>
          <div className="kpi-value">
            {equipment.feature_summary ? equipment.feature_summary.feature_count : 0}
          </div>
        </div>
      </div>

      {equipment.lifecycle_summary && (
        <div className="card">
          <h2 className="card-title">Connected Asset Intelligence Lifecycle</h2>
          <div className="grid grid-4" style={{ gap: 10, fontSize: "0.85rem" }}>
            <div>
              <strong>Fault Detection:</strong>{" "}
              <Link to="/fault-detection">
                {equipment.lifecycle_summary.latest_detection_condition || "Not run"} (
                {equipment.lifecycle_summary.latest_anomaly_count} anomalies)
              </Link>
            </div>
            <div>
              <strong>Open-Set Cases:</strong>{" "}
              <Link to="/classification">
                {equipment.lifecycle_summary.pending_investigation_cases} pending (
                {equipment.lifecycle_summary.unknown_pattern_cases} unknown)
              </Link>
            </div>
            <div>
              <strong>Forecast Risk:</strong>{" "}
              <Link to="/forecasting">
                {equipment.lifecycle_summary.latest_forecast_risk || "Not forecast"}
              </Link>
            </div>
            <div>
              <strong>Digital Twin:</strong>{" "}
              <Link to="/digital-twin">{equipment.lifecycle_summary.digital_twin_sync_status}</Link>
            </div>
            <div>
              <strong>Simulations:</strong>{" "}
              <Link to="/simulator">
                {equipment.lifecycle_summary.saved_simulations_count} saved scenario(s)
              </Link>
            </div>
            <div>
              <strong>Optimizer Plan:</strong>{" "}
              <Link to="/optimizer">
                {equipment.lifecycle_summary.latest_optimization_option || "None"} (
                {equipment.lifecycle_summary.latest_optimization_status || "—"})
              </Link>
            </div>
            <div>
              <strong>Active Work Orders:</strong>{" "}
              <Link to="/operations">{equipment.lifecycle_summary.active_work_orders}</Link>
            </div>
            <div>
              <strong>Verified Outcomes:</strong>{" "}
              <Link to="/learning">{equipment.lifecycle_summary.verified_outcomes_count}</Link>
            </div>
          </div>
        </div>
      )}

      {editing && (
        <div className="card">
          <h2 className="card-title">Edit Equipment Metadata</h2>
          <form onSubmit={handleSaveEdit} className="grid grid-3">
            <div className="form-group">
              <label className="form-label">Name</label>
              <input
                className="input"
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                required
              />
            </div>
            <div className="form-group">
              <label className="form-label">Location</label>
              <input
                className="input"
                value={editLocation}
                onChange={(e) => setEditLocation(e.target.value)}
                required
              />
            </div>
            <div className="form-group">
              <label className="form-label">Operating Status</label>
              <select
                className="select"
                value={editStatus}
                onChange={(e) => setEditStatus(e.target.value as OperatingStatus)}
              >
                <option value="operational">operational</option>
                <option value="standby">standby</option>
                <option value="maintenance">maintenance</option>
                <option value="fault">fault</option>
              </select>
            </div>
            <div style={{ gridColumn: "1 / -1" }}>
              <button type="submit" className="btn btn-primary">
                Save Changes
              </button>
            </div>
          </form>
        </div>
      )}

      <div className="grid grid-2">
        <div className="card">
          <h2 className="card-title">Asset Components</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Component</th>
                  <th>Type</th>
                  <th>Manufacturer</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {equipment.components.map((c) => (
                  <tr key={c.id}>
                    <td style={{ fontWeight: 600 }}>{c.name}</td>
                    <td>{c.component_type}</td>
                    <td>{c.manufacturer || "—"}</td>
                    <td>
                      <select
                        className="select"
                        style={{ width: 120 }}
                        value={c.status}
                        onChange={(e) =>
                          void handleUpdateComponentStatus(c.id, e.target.value as ComponentStatus)
                        }
                      >
                        <option value="healthy">healthy</option>
                        <option value="warning">warning</option>
                        <option value="critical">critical</option>
                        <option value="replaced">replaced</option>
                      </select>
                    </td>
                  </tr>
                ))}
                {equipment.components.length === 0 && (
                  <tr>
                    <td colSpan={4} style={{ color: "#64748b" }}>
                      No components recorded yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          {canManage && (
            <form onSubmit={handleAddComponent} style={{ marginTop: 16, paddingTop: 12, borderTop: "1px solid #e2e8f0" }}>
              <div style={{ fontWeight: 600, fontSize: "0.88rem", marginBottom: 8 }}>
                Add Component
              </div>
              <div className="grid grid-2" style={{ gap: 8 }}>
                <input
                  className="input"
                  required
                  placeholder="Component name"
                  value={compName}
                  onChange={(e) => setCompName(e.target.value)}
                />
                <select
                  className="select"
                  value={compType}
                  onChange={(e) => setCompType(e.target.value as ComponentType)}
                >
                  {COMPONENT_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
                <input
                  className="input"
                  placeholder="Manufacturer"
                  value={compMfg}
                  onChange={(e) => setCompMfg(e.target.value)}
                />
                <select
                  className="select"
                  value={compStatus}
                  onChange={(e) => setCompStatus(e.target.value as ComponentStatus)}
                >
                  <option value="healthy">healthy</option>
                  <option value="warning">warning</option>
                  <option value="critical">critical</option>
                </select>
              </div>
              <button type="submit" className="btn btn-secondary btn-sm" style={{ marginTop: 8 }}>
                <Plus size={14} /> Add Component
              </button>
            </form>
          )}
        </div>

        <div className="card">
          <h2 className="card-title">Maintenance History</h2>
          {equipment.maintenance_records.map((m) => (
            <div
              key={m.id}
              style={{
                padding: "10px 0",
                borderBottom: "1px solid #e2e8f0",
              }}
            >
              <div className="flex-row" style={{ justifyContent: "space-between" }}>
                <strong>{m.title}</strong>
                <span className="badge badge-info">{m.maintenance_type}</span>
              </div>
              {m.description && (
                <div style={{ fontSize: "0.85rem", color: "#475569", marginTop: 4 }}>
                  {m.description}
                </div>
              )}
              <div style={{ fontSize: "0.78rem", color: "#64748b", marginTop: 4 }}>
                {new Date(m.performed_at).toLocaleString()} • Status: {m.status}
              </div>
            </div>
          ))}

          <form onSubmit={handleAddMaintenance} style={{ marginTop: 14 }}>
            <div style={{ fontWeight: 600, fontSize: "0.88rem", marginBottom: 8 }}>
              Log Maintenance Event
            </div>
            <div className="grid grid-2" style={{ gap: 8 }}>
              <input
                className="input"
                required
                placeholder="Maintenance title"
                value={maintTitle}
                onChange={(e) => setMaintTitle(e.target.value)}
              />
              <select
                className="select"
                value={maintType}
                onChange={(e) =>
                  setMaintType(
                    e.target.value as "preventive" | "corrective" | "inspection" | "calibration"
                  )
                }
              >
                <option value="preventive">preventive</option>
                <option value="corrective">corrective</option>
                <option value="inspection">inspection</option>
                <option value="calibration">calibration</option>
              </select>
            </div>
            <textarea
              className="textarea"
              rows={2}
              placeholder="Notes / observations"
              style={{ marginTop: 8 }}
              value={maintDesc}
              onChange={(e) => setMaintDesc(e.target.value)}
            />
            <button type="submit" className="btn btn-secondary btn-sm" style={{ marginTop: 8 }}>
              <Wrench size={14} /> Log Maintenance
            </button>
          </form>
        </div>
      </div>

      <div className="card">
        <div className="flex-row" style={{ justifyContent: "space-between", marginBottom: 10 }}>
          <h2 className="card-title" style={{ margin: 0 }}>
            Connected Sensor Datasets
          </h2>
          <Link to="/ingestion" className="btn btn-primary btn-sm">
            Upload Sensor Data
          </Link>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Upload ID</th>
                <th>Filename</th>
                <th>Format</th>
                <th>Status</th>
                <th>Valid / Invalid Readings</th>
                <th>Uploaded At</th>
              </tr>
            </thead>
            <tbody>
              {equipment.sensor_uploads.map((u) => (
                <tr key={u.id}>
                  <td>#{u.id}</td>
                  <td>{u.original_filename}</td>
                  <td>{u.file_format.toUpperCase()}</td>
                  <td>
                    <span className="badge badge-info">{u.status}</span>
                  </td>
                  <td>
                    {u.row_count_valid} valid / {u.row_count_invalid} invalid
                  </td>
                  <td>{new Date(u.created_at).toLocaleString()}</td>
                </tr>
              ))}
              {equipment.sensor_uploads.length === 0 && (
                <tr>
                  <td colSpan={6} style={{ color: "#64748b" }}>
                    No sensor datasets uploaded for this asset yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
