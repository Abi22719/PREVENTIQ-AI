import type { ReactNode } from "react";
import { Line, LineChart, ResponsiveContainer } from "recharts";

export function KpiCard({
  label,
  value,
  subtext,
  icon,
  trend,
  trendTone = "neutral",
  sparklineData,
  sparklineColor = "#2563EB",
  accentColor,
}: {
  label: string;
  value: string | number;
  subtext?: string;
  icon?: ReactNode;
  trend?: string;
  trendTone?: "success" | "warning" | "danger" | "info" | "teal" | "neutral";
  sparklineData?: Array<{ v: number }>;
  sparklineColor?: string;
  accentColor?: string;
}) {
  return (
    <div className="kpi-card" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 8 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
        <span className="kpi-label">{label}</span>
        {icon && (
          <span
            style={{
              width: 32,
              height: 32,
              borderRadius: 8,
              background: "var(--bg-subtle)",
              border: "1px solid var(--border)",
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              color: accentColor ?? "var(--accent)",
              flexShrink: 0,
            }}
          >
            {icon}
          </span>
        )}
      </div>

      <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", gap: 10 }}>
        <div>
          <div className="kpi-value" style={accentColor ? { color: accentColor } : undefined}>
            {value}
          </div>
          {trend && (
            <span className={`badge badge-${trendTone}`} style={{ marginTop: 6 }}>
              {trend}
            </span>
          )}
        </div>

        {sparklineData && sparklineData.length > 1 && (
          <div style={{ width: 76, height: 34, flexShrink: 0 }}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={sparklineData}>
                <Line
                  type="monotone"
                  dataKey="v"
                  stroke={sparklineColor}
                  strokeWidth={2}
                  dot={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {subtext && (
        <div style={{ fontSize: "0.76rem", color: "var(--text-secondary)", lineHeight: 1.3 }}>
          {subtext}
        </div>
      )}
    </div>
  );
}
