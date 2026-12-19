import type { ReactNode } from "react";

export function ChartContainer({
  title,
  subtitle,
  action,
  height = 280,
  children,
}: {
  title: string;
  subtitle?: string;
  action?: ReactNode;
  height?: number;
  children: ReactNode;
}) {
  return (
    <div className="card" style={{ marginBottom: 0 }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-start",
          gap: 12,
          marginBottom: 14,
          flexWrap: "wrap",
        }}
      >
        <div>
          <h3 className="card-title" style={{ margin: 0 }}>{title}</h3>
          {subtitle && (
            <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)", marginTop: 2 }}>
              {subtitle}
            </div>
          )}
        </div>
        {action}
      </div>
      <div style={{ width: "100%", height }}>{children}</div>
    </div>
  );
}
