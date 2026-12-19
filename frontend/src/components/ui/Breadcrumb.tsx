import { ChevronRight } from "lucide-react";
import { Link } from "react-router-dom";

export interface BreadcrumbSegment {
  label: string;
  to?: string;
}

export function Breadcrumb({ items }: { items: BreadcrumbSegment[] }) {
  return (
    <nav className="breadcrumb" aria-label="Breadcrumb">
      {items.map((item, idx) => {
        const isLast = idx === items.length - 1;
        return (
          <span key={item.label} style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            {idx > 0 && <ChevronRight size={14} style={{ color: "var(--text-muted)" }} />}
            {item.to && !isLast ? (
              <Link to={item.to} style={{ color: "var(--text-secondary)" }}>
                {item.label}
              </Link>
            ) : (
              <span className={isLast ? "breadcrumb-current" : undefined}>{item.label}</span>
            )}
          </span>
        );
      })}
    </nav>
  );
}
