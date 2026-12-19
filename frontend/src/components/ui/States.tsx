import type { ReactNode } from "react";
import { AlertTriangle, Inbox } from "lucide-react";

export function LoadingSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className="card" aria-busy="true" aria-label="Loading content">
      <div className="skeleton" style={{ height: 18, width: "35%", marginBottom: 14 }} />
      {Array.from({ length: rows }).map((_, i) => (
        <div
          key={i}
          className="skeleton"
          style={{ height: 14, width: `${92 - (i % 3) * 12}%`, marginBottom: 10 }}
        />
      ))}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
  icon,
}: {
  title: string;
  description: string;
  action?: ReactNode;
  icon?: ReactNode;
}) {
  return (
    <div
      className="card"
      style={{
        textAlign: "center",
        padding: "36px 20px",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: 10,
      }}
    >
      <div
        style={{
          width: 44,
          height: 44,
          borderRadius: 12,
          background: "var(--bg-subtle)",
          border: "1px solid var(--border)",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          color: "var(--text-secondary)",
        }}
      >
        {icon ?? <Inbox size={20} />}
      </div>
      <div style={{ fontWeight: 600, fontSize: "0.96rem", color: "var(--text-primary)" }}>{title}</div>
      <div style={{ fontSize: "0.84rem", color: "var(--text-secondary)", maxWidth: 440 }}>{description}</div>
      {action && <div style={{ marginTop: 4 }}>{action}</div>}
    </div>
  );
}

export function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="alert alert-error" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <AlertTriangle size={17} />
        <span>{message}</span>
      </div>
      {onRetry && (
        <button type="button" className="btn btn-secondary btn-sm" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}
