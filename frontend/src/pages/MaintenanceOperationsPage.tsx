import { FormEvent, useEffect, useState } from "react";
import { Calendar, Check, ClipboardList, Package, Plus } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type {
  EquipmentListResponse,
  EquipmentSummary,
  SparePart,
  TechnicianAvailability,
  WorkOrder,
} from "../types";

export function MaintenanceOperationsPage() {
  const { hasRole } = useAuth();
  const isManager = hasRole("Admin", "Facility Manager");

  const [equipmentList, setEquipmentList] = useState<EquipmentSummary[]>([]);
  const [workOrders, setWorkOrders] = useState<WorkOrder[]>([]);
  const [technicians, setTechnicians] = useState<TechnicianAvailability[]>([]);
  const [inventory, setInventory] = useState<SparePart[]>([]);
  const [selectedWo, setSelectedWo] = useState<WorkOrder | null>(null);

  // Create WO form
  const [eqId, setEqId] = useState(0);
  const [issue, setIssue] = useState("");
  const [action, setAction] = useState("");
  const [priority, setPriority] = useState<"low" | "medium" | "high" | "critical">("high");
  const [dueDate, setDueDate] = useState(new Date(Date.now() + 3 * 86400000).toISOString().slice(0, 10));

  // Manager assign & parts
  const [assignTechId, setAssignTechId] = useState(0);
  const [allocPartId, setAllocPartId] = useState(0);

  // Technician update
  const [techNotes, setTechNotes] = useState("");
  const [techFindings, setTechFindings] = useState("");

  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadAll = async () => {
    try {
      const [eqRes, woRes, techRes, invRes] = await Promise.all([
        apiRequest<EquipmentListResponse>("/equipment?page_size=50"),
        apiRequest<WorkOrder[]>("/operations/work-orders"),
        apiRequest<TechnicianAvailability[]>("/operations/technicians"),
        apiRequest<SparePart[]>("/operations/inventory"),
      ]);
      setEquipmentList(eqRes.items);
      setWorkOrders(woRes);
      setTechnicians(techRes);
      setInventory(invRes);

      if (eqRes.items.length > 0 && eqId === 0) setEqId(eqRes.items[0].id);
      if (techRes.length > 0 && assignTechId === 0) setAssignTechId(techRes[0].user_id);
      if (invRes.length > 0 && allocPartId === 0) setAllocPartId(invRes[0].id);
      if (woRes.length > 0 && !selectedWo) setSelectedWo(woRes[0]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load operations workspace.");
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  const handleCreateWo = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      const wo = await apiRequest<WorkOrder>("/operations/work-orders", {
        method: "POST",
        body: JSON.stringify({
          equipment_id: eqId,
          suspected_issue: issue,
          recommended_action: action,
          priority,
          due_date: dueDate,
        }),
      });
      setIssue("");
      setAction("");
      setSelectedWo(wo);
      setNotice(`Work order ${wo.work_order_code} created (pending manager approval).`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create work order.");
    }
  };

  const handleManagerAction = async (
    woId: number,
    act: "approve" | "reject" | "assign" | "reschedule" | "cancel",
    extra: Record<string, unknown> = {}
  ) => {
    setError("");
    setNotice("");
    try {
      const updated = await apiRequest<WorkOrder>(`/operations/work-orders/${woId}/manager-action`, {
        method: "POST",
        body: JSON.stringify({ action: act, ...extra }),
      });
      setSelectedWo(updated);
      setNotice(`Action '${act}' applied to ${updated.work_order_code}.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Manager action failed.");
    }
  };

  const handleTechUpdate = async (woId: number, nextStatus?: "In Progress" | "Completed") => {
    setError("");
    setNotice("");
    try {
      const updated = await apiRequest<WorkOrder>(`/operations/work-orders/${woId}/technician-update`, {
        method: "PATCH",
        body: JSON.stringify({
          status: nextStatus,
          technician_notes: techNotes || undefined,
          findings: techFindings || undefined,
        }),
      });
      setSelectedWo(updated);
      setNotice(
        nextStatus === "Completed"
          ? `Work order ${updated.work_order_code} completed and recorded in equipment maintenance history.`
          : `Work order ${updated.work_order_code} updated.`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Update failed.");
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Maintenance Operations &amp; Resource Planning</h1>
          <p className="page-subtitle">
            Manage work orders, manager approvals, technician assignments, spare parts inventory, schedule calendar, and audit trails.
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      {isManager && (
        <div className="card">
          <h2 className="card-title">Create Work Order (Requires Manager Approval Before Dispatch)</h2>
          <form onSubmit={handleCreateWo} className="grid grid-4" style={{ alignItems: "end" }}>
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label className="form-label">Equipment</label>
              <select className="select" value={eqId} onChange={(e) => setEqId(Number(e.target.value))}>
                {equipmentList.map((eq) => (
                  <option key={eq.id} value={eq.id}>
                    {eq.asset_id} — {eq.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label className="form-label">Suspected Issue</label>
              <input
                className="input"
                required
                value={issue}
                onChange={(e) => setIssue(e.target.value)}
                placeholder="Elevated static pressure across filter bank"
              />
            </div>
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label className="form-label">Recommended Action</label>
              <input
                className="input"
                required
                value={action}
                onChange={(e) => setAction(e.target.value)}
                placeholder="Inspect & replace MERV-13 filter bank"
              />
            </div>
            <div className="grid grid-2" style={{ gap: 8 }}>
              <select
                className="select"
                value={priority}
                onChange={(e) =>
                  setPriority(e.target.value as "low" | "medium" | "high" | "critical")
                }
              >
                <option value="low">low</option>
                <option value="medium">medium</option>
                <option value="high">high</option>
                <option value="critical">critical</option>
              </select>
              <input
                type="date"
                className="input"
                value={dueDate}
                onChange={(e) => setDueDate(e.target.value)}
              />
            </div>
            <div>
              <button type="submit" className="btn btn-primary">
                <Plus size={15} /> Create Work Order
              </button>
            </div>
          </form>
        </div>
      )}

      <div className="grid grid-2">
        <div className="card table-wrap">
          <h2 className="card-title">
            <ClipboardList size={16} style={{ verticalAlign: "middle", marginRight: 6 }} />
            Work Orders ({workOrders.length})
          </h2>
          <table>
            <thead>
              <tr>
                <th>Code</th>
                <th>Issue</th>
                <th>Priority</th>
                <th>Status</th>
                <th>Approval</th>
                <th>Due Date</th>
              </tr>
            </thead>
            <tbody>
              {workOrders.map((wo) => (
                <tr
                  key={wo.id}
                  onClick={() => setSelectedWo(wo)}
                  style={{
                    cursor: "pointer",
                    background: selectedWo?.id === wo.id ? "#f0f9ff" : undefined,
                  }}
                >
                  <td style={{ fontWeight: 600 }}>{wo.work_order_code}</td>
                  <td>{wo.suspected_issue}</td>
                  <td>
                    <span className="badge badge-info">{wo.priority}</span>
                  </td>
                  <td>
                    <span
                      className={`badge ${
                        wo.status === "Completed"
                          ? "badge-success"
                          : wo.status === "Cancelled"
                          ? "badge-danger"
                          : "badge-warning"
                      }`}
                    >
                      {wo.status}
                    </span>
                  </td>
                  <td>{wo.manager_approval_status}</td>
                  <td>{wo.due_date}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {selectedWo && (
          <div className="card">
            <h2 className="card-title">
              {selectedWo.work_order_code} — Action &amp; Audit Panel
            </h2>
            <p style={{ fontSize: "0.88rem" }}>
              <strong>Asset #{selectedWo.equipment_id}</strong> • Status:{" "}
              <span className="badge badge-info">{selectedWo.status}</span> • Manager Approval:{" "}
              <span className="badge badge-warning">{selectedWo.manager_approval_status}</span>
              <br />
              <strong>Action:</strong> {selectedWo.recommended_action}
              {selectedWo.parts_allocated.length > 0 && (
                <>
                  <br />
                  <strong>Parts Allocated:</strong>{" "}
                  {selectedWo.parts_allocated.map((p) => `${p.name} (x${p.quantity})`).join(", ")}
                </>
              )}
            </p>

            {isManager && (
              <div style={{ padding: "10px 0", borderTop: "1px solid #e2e8f0" }}>
                <div className="flex-row" style={{ marginBottom: 8 }}>
                  {selectedWo.manager_approval_status === "pending_approval" && (
                    <>
                      <button
                        className="btn btn-primary btn-sm"
                        onClick={() => void handleManagerAction(selectedWo.id, "approve")}
                      >
                        <Check size={14} /> Approve
                      </button>
                      <button
                        className="btn btn-danger btn-sm"
                        onClick={() => void handleManagerAction(selectedWo.id, "reject")}
                      >
                        Reject
                      </button>
                    </>
                  )}
                  <select
                    className="select"
                    style={{ width: 170 }}
                    value={assignTechId}
                    onChange={(e) => setAssignTechId(Number(e.target.value))}
                  >
                    {technicians.map((t) => (
                      <option key={t.user_id} value={t.user_id}>
                        {t.user_name} ({t.is_available ? "Avail" : "Busy"})
                      </option>
                    ))}
                  </select>
                  <select
                    className="select"
                    style={{ width: 170 }}
                    value={allocPartId}
                    onChange={(e) => setAllocPartId(Number(e.target.value))}
                  >
                    {inventory.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.part_number} ({p.quantity_on_hand} left)
                      </option>
                    ))}
                  </select>
                  <button
                    className="btn btn-secondary btn-sm"
                    onClick={() =>
                      void handleManagerAction(selectedWo.id, "assign", {
                        assigned_technician_id: assignTechId,
                        part_allocations: allocPartId ? [{ part_id: allocPartId, quantity: 1 }] : [],
                      })
                    }
                  >
                    Assign Tech &amp; Part
                  </button>
                </div>
              </div>
            )}

            <div style={{ paddingTop: 10, borderTop: "1px solid #e2e8f0" }}>
              <div style={{ fontWeight: 600, fontSize: "0.86rem", marginBottom: 6 }}>
                Technician Inspection Notes &amp; Completion
              </div>
              <input
                className="input"
                style={{ marginBottom: 6 }}
                placeholder="Technician notes"
                value={techNotes}
                onChange={(e) => setTechNotes(e.target.value)}
              />
              <input
                className="input"
                style={{ marginBottom: 8 }}
                placeholder="Confirmed findings"
                value={techFindings}
                onChange={(e) => setTechFindings(e.target.value)}
              />
              <div className="flex-row">
                <button
                  className="btn btn-secondary btn-sm"
                  onClick={() => void handleTechUpdate(selectedWo.id, "In Progress")}
                >
                  Mark In Progress
                </button>
                <button
                  className="btn btn-primary btn-sm"
                  onClick={() => void handleTechUpdate(selectedWo.id, "Completed")}
                >
                  Complete &amp; Log to Asset History
                </button>
              </div>
            </div>

            <div style={{ marginTop: 14 }}>
              <strong style={{ fontSize: "0.84rem" }}>Audit Trail ({selectedWo.audit_logs.length}):</strong>
              <ul style={{ fontSize: "0.78rem", color: "#475569", paddingLeft: 18, margin: "4px 0" }}>
                {selectedWo.audit_logs.map((a) => (
                  <li key={a.id}>
                    <strong>{a.action}</strong> ({new Date(a.created_at).toLocaleString()}): {a.note}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </div>

      <div className="grid grid-2">
        <div className="card">
          <h2 className="card-title">
            <Calendar size={16} style={{ verticalAlign: "middle", marginRight: 6 }} />
            Maintenance Schedule Calendar (Upcoming Due Dates)
          </h2>
          <div className="grid grid-3" style={{ gap: 10 }}>
            {workOrders
              .filter((w) => w.status !== "Cancelled")
              .slice(0, 9)
              .map((w) => (
                <div
                  key={w.id}
                  style={{
                    border: "1px solid #cbd5e1",
                    borderRadius: 8,
                    padding: 10,
                    background: "#f8fafc",
                  }}
                >
                  <div style={{ fontWeight: 700, fontSize: "0.82rem", color: "#0284c7" }}>
                    {w.due_date}
                  </div>
                  <div style={{ fontWeight: 600, fontSize: "0.85rem" }}>{w.work_order_code}</div>
                  <div style={{ fontSize: "0.78rem", color: "#475569" }}>{w.suspected_issue}</div>
                </div>
              ))}
          </div>
        </div>

        <div className="card table-wrap">
          <h2 className="card-title">
            <Package size={16} style={{ verticalAlign: "middle", marginRight: 6 }} />
            Spare Parts Inventory &amp; Technician Availability
          </h2>
          <table>
            <thead>
              <tr>
                <th>Part</th>
                <th>Type</th>
                <th>On Hand</th>
                <th>Unit Cost</th>
              </tr>
            </thead>
            <tbody>
              {inventory.map((p) => (
                <tr key={p.id}>
                  <td>
                    <strong>{p.part_number}</strong> — {p.name}
                  </td>
                  <td>{p.component_type}</td>
                  <td>
                    <span className={`badge ${p.quantity_on_hand <= p.reorder_level ? "badge-danger" : "badge-success"}`}>
                      {p.quantity_on_hand}
                    </span>
                  </td>
                  <td>${p.unit_cost_usd}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
