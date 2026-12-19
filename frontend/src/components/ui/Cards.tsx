import { Cpu, MapPin, ShieldAlert } from "lucide-react";
import { Link } from "react-router-dom";
import type { EarlyWarningAlert, Equipment } from "../../types";
import { StatusBadge } from "./StatusBadge";

export function EquipmentCard({ equipment }: { equipment: Equipment }) {
  return (
    <div className="card" style={{ marginBottom: 0, display: "flex", flexDirection: "column", gap: 10 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
        <div>
          <span className="mono" style={{ fontSize: "0.75rem", color: "var(--accent)", fontWeight: 600 }}>
            {equipment.asset_id}
          </span>
          <h4 style={{ margin: "2px 0 0", fontSize: "0.96rem", fontWeight: 600 }}>{equipment.name}</h4>
        </div>
        <StatusBadge status={equipment.operating_status} />
      </div>
      <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)", display: "flex", gap: 12, flexWrap: "wrap" }}>
        <span><Cpu size={13} style={{ verticalAlign: "middle", marginRight: 4 }} />{equipment.category} · {equipment.manufacturer}</span>
        <span><MapPin size={13} style={{ verticalAlign: "middle", marginRight: 4 }} />{equipment.location}</span>
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", paddingTop: 8, borderTop: "1px solid var(--border)", fontSize: "0.78rem" }}>
        <span style={{ color: "var(--text-secondary)" }}>
          Components: <strong>{equipment.component_count}</strong> · Quality:{" "}
          <strong>{equipment.latest_quality_score != null ? `${equipment.latest_quality_score.toFixed(1)}%` : "N/A"}</strong>
        </span>
        <Link to={`/equipment/${equipment.id}`} className="btn btn-secondary btn-sm">Inspect</Link>
      </div>
    </div>
  );
}

export function AlertCard({
  alert,
  onAcknowledge,
}: {
  alert: EarlyWarningAlert;
  onAcknowledge?: (id: number) => void;
}) {
  return (
    <div className="card" style={{ marginBottom: 0 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 10 }}>
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <ShieldAlert size={16} color="var(--warning)" />
            <strong>{alert.equipment_name || `Asset #${alert.equipment_id}`}</strong>
            <StatusBadge status={alert.warning_level} />
            <StatusBadge status={alert.alert_status} />
          </div>
          <p style={{ margin: "6px 0", fontSize: "0.85rem", color: "var(--text-primary)" }}>
            {alert.detected_abnormality}
          </p>
          <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
            Recommended: {alert.recommended_action}
          </div>
        </div>
        <div style={{ display: "flex", gap: 6, flexShrink: 0 }}>
          <Link to="/investigation-agent" className="btn btn-secondary btn-sm">Investigate</Link>
          {alert.alert_status === "active" && onAcknowledge && (
            <button type="button" className="btn btn-primary btn-sm" onClick={() => onAcknowledge(alert.id)}>
              Acknowledge
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
