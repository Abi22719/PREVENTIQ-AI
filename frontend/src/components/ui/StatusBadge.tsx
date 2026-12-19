import type { ReactNode } from "react";

export type BadgeTone = "success" | "warning" | "danger" | "info" | "teal" | "neutral";

const STATUS_MAP: Record<string, BadgeTone> = {
  normal: "success",
  operational: "success",
  healthy: "success",
  online: "success",
  verified_outcome: "success",
  confirmed_fact: "success",
  confirmed: "success",
  completed: "success",
  helpful: "success",
  synced: "success",

  attention: "info",
  standby: "info",
  informational: "info",
  low: "info",
  in_progress: "info",

  warning: "warning",
  degraded: "warning",
  medium: "warning",
  suspected: "warning",
  suspected_hypothesis: "warning",
  simulated: "warning",
  pending: "warning",
  maintenance: "warning",
  faulty_sensor: "warning",
  sensor_communication_failure: "warning",

  critical: "danger",
  fault: "danger",
  offline: "danger",
  high: "danger",
  genuine_equipment_malfunction: "danger",
  failed_offline: "danger",
};

export function StatusBadge({
  status,
  tone,
  icon,
  label,
}: {
  status: string;
  tone?: BadgeTone;
  icon?: ReactNode;
  label?: string;
}) {
  const key = status.trim().toLowerCase().replace(/\s+/g, "_");
  const resolvedTone = tone ?? STATUS_MAP[key] ?? "neutral";
  return (
    <span className={`badge badge-${resolvedTone}`}>
      {icon}
      {label ?? status.replace(/_/g, " ")}
    </span>
  );
}
