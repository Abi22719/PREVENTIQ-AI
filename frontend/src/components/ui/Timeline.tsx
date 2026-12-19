import { StatusBadge } from "./StatusBadge";

export interface TimelineItem {
  id: string | number;
  title: string;
  subtitle?: string;
  timestamp: string;
  status?: string;
  description: string;
}

export function Timeline({ items }: { items: TimelineItem[] }) {
  if (items.length === 0) {
    return (
      <p style={{ color: "var(--text-secondary)", fontSize: "0.86rem", margin: 0 }}>
        No historical timeline events recorded yet.
      </p>
    );
  }
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 0 }}>
      {items.map((item, idx) => {
        const isLast = idx === items.length - 1;
        return (
          <div key={item.id} style={{ display: "flex", gap: 14 }}>
            <div style={{ display: "flex", flexDirection: "column", alignItems: "center", width: 18 }}>
              <span
                style={{
                  width: 11,
                  height: 11,
                  borderRadius: "999px",
                  background: "var(--accent)",
                  border: "2px solid var(--bg-surface)",
                  boxShadow: "0 0 0 2px var(--accent-soft)",
                  marginTop: 5,
                  flexShrink: 0,
                }}
              />
              {!isLast && (
                <span style={{ width: 2, flex: 1, background: "var(--border)", margin: "4px 0" }} />
              )}
            </div>

            <div style={{ flex: 1, paddingBottom: isLast ? 0 : 18 }}>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: 8,
                  flexWrap: "wrap",
                }}
              >
                <div style={{ fontWeight: 600, fontSize: "0.9rem", color: "var(--text-primary)" }}>
                  {item.title}
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  {item.status && <StatusBadge status={item.status} />}
                  <span className="mono" style={{ fontSize: "0.74rem", color: "var(--text-secondary)" }}>
                    {item.timestamp}
                  </span>
                </div>
              </div>
              {item.subtitle && (
                <div style={{ fontSize: "0.76rem", color: "var(--text-muted)", marginTop: 2 }}>
                  {item.subtitle}
                </div>
              )}
              <div style={{ fontSize: "0.85rem", color: "var(--text-secondary)", marginTop: 4 }}>
                {item.description}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
