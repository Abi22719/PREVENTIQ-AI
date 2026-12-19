import { useEffect, useState } from "react";
import { Shield } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import type { SystemAuditLogItem } from "../types";

export function AuditLogsPage() {
  const [logs, setLogs] = useState<SystemAuditLogItem[]>([]);
  const [moduleFilter, setModuleFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadLogs = async () => {
    setLoading(true);
    setError("");
    try {
      const qs = moduleFilter ? `?module=${encodeURIComponent(moduleFilter)}` : "";
      const data = await apiRequest<SystemAuditLogItem[]>(`/audit-logs${qs}`);
      setLogs(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load system audit logs.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadLogs();
  }, [moduleFilter]);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">
            <Shield size={22} style={{ verticalAlign: "middle", marginRight: 8 }} />
            System Audit Trail
          </h1>
          <p className="page-subtitle">
            Immutable cross-module audit log of authentication, equipment changes, fault detections, approvals, work orders, and model governance.
          </p>
        </div>
        <select
          className="select"
          style={{ width: 200 }}
          value={moduleFilter}
          onChange={(e) => setModuleFilter(e.target.value)}
        >
          <option value="">All Modules</option>
          <option value="auth">auth</option>
          <option value="equipment">equipment</option>
          <option value="fault_detection">fault_detection</option>
          <option value="optimizer">optimizer</option>
          <option value="operations">operations</option>
          <option value="learning">learning</option>
        </select>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      <div className="card table-wrap">
        {loading ? (
          <p style={{ color: "#64748b" }}>Loading audit logs...</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Timestamp</th>
                <th>Module</th>
                <th>Action</th>
                <th>Actor</th>
                <th>Entity</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {logs.map((l) => (
                <tr key={l.id}>
                  <td style={{ whiteSpace: "nowrap", fontSize: "0.82rem" }}>
                    {new Date(l.created_at).toLocaleString()}
                  </td>
                  <td>
                    <span className="badge badge-info">{l.module}</span>
                  </td>
                  <td style={{ fontWeight: 600 }}>{l.action}</td>
                  <td style={{ fontSize: "0.83rem" }}>
                    {l.actor_email || "system"} {l.actor_role ? `(${l.actor_role})` : ""}
                  </td>
                  <td style={{ fontSize: "0.83rem" }}>
                    {l.entity_type} #{l.entity_id ?? "—"}
                  </td>
                  <td style={{ fontSize: "0.78rem", color: "#475569" }}>
                    <code>{JSON.stringify(l.details)}</code>
                  </td>
                </tr>
              ))}
              {logs.length === 0 && (
                <tr>
                  <td colSpan={6} style={{ color: "#64748b", textAlign: "center", padding: 20 }}>
                    No audit log entries recorded yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
