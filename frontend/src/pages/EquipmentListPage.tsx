import { FormEvent, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Search } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type {
  EquipmentCategory,
  EquipmentListResponse,
  OperatingStatus,
} from "../types";

const CATEGORIES: EquipmentCategory[] = [
  "AHU",
  "chiller",
  "cooling tower",
  "pump",
  "fan",
  "motor",
];

const STATUSES: OperatingStatus[] = [
  "operational",
  "standby",
  "maintenance",
  "fault",
  "archived",
];

export function statusBadgeClass(status: string) {
  if (status === "operational" || status === "healthy") return "badge-success";
  if (status === "standby" || status === "maintenance" || status === "warning") return "badge-warning";
  if (status === "fault" || status === "critical") return "badge-danger";
  return "badge-neutral";
}

export function EquipmentListPage() {
  const { hasRole } = useAuth();
  const canManage = hasRole("Admin", "Facility Manager");

  const [data, setData] = useState<EquipmentListResponse | null>(null);
  const [q, setQ] = useState("");
  const [category, setCategory] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [includeArchived, setIncludeArchived] = useState(false);
  const [page, setPage] = useState(1);
  const [error, setError] = useState("");
  const [showCreateModal, setShowCreateModal] = useState(false);

  // Create form state
  const [assetId, setAssetId] = useState("");
  const [name, setName] = useState("");
  const [newCategory, setNewCategory] = useState<EquipmentCategory>("AHU");
  const [manufacturer, setManufacturer] = useState("");
  const [model, setModel] = useState("");
  const [location, setLocation] = useState("");
  const [installationDate, setInstallationDate] = useState("2025-01-15");
  const [opStatus, setOpStatus] = useState<OperatingStatus>("operational");

  const fetchEquipment = async () => {
    setError("");
    const params = new URLSearchParams({
      page: String(page),
      page_size: "10",
      include_archived: String(includeArchived),
    });
    if (q.trim()) params.set("q", q.trim());
    if (category) params.set("category", category);
    if (statusFilter) params.set("operating_status", statusFilter);

    try {
      const res = await apiRequest<EquipmentListResponse>(`/equipment?${params.toString()}`);
      setData(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load equipment.");
    }
  };

  useEffect(() => {
    void fetchEquipment();
  }, [page, category, statusFilter, includeArchived]);

  const handleSearchSubmit = (e: FormEvent) => {
    e.preventDefault();
    setPage(1);
    void fetchEquipment();
  };

  const handleCreateEquipment = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiRequest("/equipment", {
        method: "POST",
        body: JSON.stringify({
          asset_id: assetId,
          name,
          category: newCategory,
          manufacturer,
          model,
          location,
          installation_date: installationDate,
          operating_status: opStatus,
        }),
      });
      setShowCreateModal(false);
      setAssetId("");
      setName("");
      setManufacturer("");
      setModel("");
      setLocation("");
      await fetchEquipment();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to register equipment.");
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Equipment &amp; Asset Registry</h1>
          <p className="page-subtitle">
            Manage HVAC systems, AHUs, components, maintenance history, and connected telemetry.
          </p>
        </div>
        {canManage && (
          <button className="btn btn-primary" onClick={() => setShowCreateModal(true)}>
            <Plus size={16} />
            Register Equipment
          </button>
        )}
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      <div className="card">
        <form onSubmit={handleSearchSubmit} className="flex-row">
          <div style={{ flex: "1 1 240px", position: "relative" }}>
            <input
              className="input"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search name, asset ID, manufacturer, model, location..."
            />
          </div>
          <select
            className="select"
            style={{ width: 170 }}
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Categories</option>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <select
            className="select"
            style={{ width: 170 }}
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Statuses</option>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
          <label className="flex-row" style={{ fontSize: "0.86rem", cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={includeArchived}
              onChange={(e) => {
                setIncludeArchived(e.target.checked);
                setPage(1);
              }}
            />
            Include archived
          </label>
          <button type="submit" className="btn btn-secondary">
            <Search size={15} /> Search
          </button>
        </form>
      </div>

      <div className="card table-wrap">
        <table>
          <thead>
            <tr>
              <th>Asset ID</th>
              <th>Equipment Name</th>
              <th>Category</th>
              <th>Manufacturer / Model</th>
              <th>Location</th>
              <th>Status</th>
              <th>Components</th>
              <th>Datasets</th>
              <th>Trust Score</th>
            </tr>
          </thead>
          <tbody>
            {data?.items.map((eq) => (
              <tr key={eq.id}>
                <td style={{ fontWeight: 600 }}>
                  <Link to={`/equipment/${eq.id}`}>{eq.asset_id}</Link>
                </td>
                <td>
                  <Link to={`/equipment/${eq.id}`} style={{ color: "#0f172a", fontWeight: 500 }}>
                    {eq.name}
                  </Link>
                </td>
                <td>
                  <span className="badge badge-info">{eq.category}</span>
                </td>
                <td>
                  {eq.manufacturer} {eq.model}
                </td>
                <td>{eq.location}</td>
                <td>
                  <span className={`badge ${statusBadgeClass(eq.operating_status)}`}>
                    {eq.operating_status}
                  </span>
                </td>
                <td>{eq.component_count}</td>
                <td>{eq.upload_count}</td>
                <td>
                  {eq.latest_quality_score != null ? (
                    <span
                      className={`badge ${
                        eq.latest_quality_score >= 80
                          ? "badge-success"
                          : eq.latest_quality_score >= 60
                          ? "badge-warning"
                          : "badge-danger"
                      }`}
                    >
                      {eq.latest_quality_score.toFixed(1)} / 100
                    </span>
                  ) : (
                    <span style={{ color: "#94a3b8" }}>Not analyzed</span>
                  )}
                </td>
              </tr>
            ))}
            {data && data.items.length === 0 && (
              <tr>
                <td colSpan={9} style={{ textAlign: "center", padding: 24, color: "#64748b" }}>
                  No equipment matched your search criteria.
                </td>
              </tr>
            )}
          </tbody>
        </table>

        {data && data.total_pages > 1 && (
          <div className="flex-row" style={{ justifyContent: "space-between", marginTop: 14 }}>
            <span style={{ fontSize: "0.85rem", color: "#64748b" }}>
              Page {data.page} of {data.total_pages} ({data.total} total assets)
            </span>
            <div className="flex-row">
              <button
                className="btn btn-secondary btn-sm"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
              >
                Previous
              </button>
              <button
                className="btn btn-secondary btn-sm"
                disabled={page >= data.total_pages}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>

      {showCreateModal && (
        <div className="modal-backdrop">
          <div className="modal-card">
            <h2 style={{ marginTop: 0 }}>Register HVAC Equipment</h2>
            <form onSubmit={handleCreateEquipment}>
              <div className="grid grid-2" style={{ gap: 10 }}>
                <div className="form-group">
                  <label className="form-label">Asset ID</label>
                  <input
                    className="input"
                    required
                    value={assetId}
                    onChange={(e) => setAssetId(e.target.value)}
                    placeholder="AHU-BLDG2-04"
                  />
                </div>
                <div className="form-group">
                  <label className="form-label">Category</label>
                  <select
                    className="select"
                    value={newCategory}
                    onChange={(e) => setNewCategory(e.target.value as EquipmentCategory)}
                  >
                    {CATEGORIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="form-group">
                <label className="form-label">Equipment Name</label>
                <input
                  className="input"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="South Wing Supply Air Handling Unit"
                />
              </div>
              <div className="grid grid-2" style={{ gap: 10 }}>
                <div className="form-group">
                  <label className="form-label">Manufacturer</label>
                  <input
                    className="input"
                    required
                    value={manufacturer}
                    onChange={(e) => setManufacturer(e.target.value)}
                    placeholder="Carrier"
                  />
                </div>
                <div className="form-group">
                  <label className="form-label">Model</label>
                  <input
                    className="input"
                    required
                    value={model}
                    onChange={(e) => setModel(e.target.value)}
                    placeholder="39HQ-12"
                  />
                </div>
              </div>
              <div className="form-group">
                <label className="form-label">Location</label>
                <input
                  className="input"
                  required
                  value={location}
                  onChange={(e) => setLocation(e.target.value)}
                  placeholder="Building 2 - Mechanical Room 3B"
                />
              </div>
              <div className="grid grid-2" style={{ gap: 10 }}>
                <div className="form-group">
                  <label className="form-label">Installation Date</label>
                  <input
                    type="date"
                    className="input"
                    required
                    value={installationDate}
                    onChange={(e) => setInstallationDate(e.target.value)}
                  />
                </div>
                <div className="form-group">
                  <label className="form-label">Operating Status</label>
                  <select
                    className="select"
                    value={opStatus}
                    onChange={(e) => setOpStatus(e.target.value as OperatingStatus)}
                  >
                    <option value="operational">operational</option>
                    <option value="standby">standby</option>
                    <option value="maintenance">maintenance</option>
                    <option value="fault">fault</option>
                  </select>
                </div>
              </div>
              <div className="flex-row" style={{ justifyContent: "flex-end", marginTop: 12 }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setShowCreateModal(false)}
                >
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary">
                  Save Asset
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
