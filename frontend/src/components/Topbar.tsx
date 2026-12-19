import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  Bell,
  Calendar,
  HelpCircle,
  LogOut,
  Menu,
  Moon,
  Search,
  Settings,
  Sun,
  UserCircle,
} from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import type { Equipment, PlatformNotification } from "../types";
import { Breadcrumb, Modal } from "./ui";

const ROUTE_META: Record<string, { section: string; label: string }> = {
  "/overview": { section: "Overview", label: "Executive Dashboard" },
  "/equipment": { section: "Monitoring", label: "Equipment Monitoring" },
  "/sensor-diagnostics": { section: "Monitoring", label: "Sensor Diagnostics" },
  "/early-warnings": { section: "Monitoring", label: "Early Warning Center" },
  "/investigation-agent": { section: "Intelligence", label: "AI Failure Investigation" },
  "/what-if": { section: "Intelligence", label: "What-If Decision Intelligence" },
  "/health-history": { section: "Intelligence", label: "Equipment Health History" },
  "/energy-carbon": { section: "Intelligence", label: "Energy & Carbon Intelligence" },
  "/copilot": { section: "Assistance", label: "Technician AI Copilot" },
  "/edge-monitoring": { section: "Infrastructure", label: "Edge & Offline Monitoring" },
  "/operations": { section: "Management", label: "Maintenance Management" },
  "/reports": { section: "Management", label: "Reports & Analytics" },
  "/settings": { section: "Management", label: "Settings" },
  "/profile": { section: "Account", label: "My Profile" },
  "/audit-logs": { section: "Management", label: "Audit Trail" },
  "/admin/users": { section: "Management", label: "Users & Roles" },
  "/ingestion": { section: "Engineering Lab", label: "Sensor Data Ingestion" },
  "/quality": { section: "Engineering Lab", label: "Sensor Trust Engine" },
  "/preprocessing": { section: "Engineering Lab", label: "AI Feature Pipeline" },
  "/fault-detection": { section: "Engineering Lab", label: "Fault Detection" },
  "/classification": { section: "Engineering Lab", label: "Open-Set Investigation" },
  "/forecasting": { section: "Engineering Lab", label: "Forecasting & RUL" },
  "/explainability": { section: "Engineering Lab", label: "SHAP Explainability" },
  "/causal": { section: "Engineering Lab", label: "Causal Investigation" },
  "/bayesian": { section: "Engineering Lab", label: "Bayesian Diagnosis" },
  "/knowledge-graph": { section: "Engineering Lab", label: "Knowledge Graph" },
  "/digital-twin": { section: "Engineering Lab", label: "Digital Twin" },
  "/simulator": { section: "Engineering Lab", label: "Counterfactual Simulator" },
  "/calibration": { section: "Engineering Lab", label: "Calibration & Validation" },
  "/optimizer": { section: "Engineering Lab", label: "Maintenance Optimizer" },
  "/learning": { section: "Engineering Lab", label: "Continuous Learning" },
};

export function Topbar({
  notifications,
  unreadCount,
  onNotificationClick,
  onMarkAllRead,
  onOpenMobileMenu,
  onLogout,
}: {
  notifications: PlatformNotification[];
  unreadCount: number;
  onNotificationClick: (n: PlatformNotification) => void;
  onMarkAllRead: () => void;
  onOpenMobileMenu: () => void;
  onLogout: () => void;
}) {
  const { user } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const location = useLocation();
  const navigate = useNavigate();

  const [showNotifs, setShowNotifs] = useState(false);
  const [showProfileMenu, setShowProfileMenu] = useState(false);
  const [showHelp, setShowHelp] = useState(false);
  const [searchTerm, setSearchTerm] = useState("");
  const [searchResults, setSearchResults] = useState<Equipment[]>([]);

  useEffect(() => {
    const q = searchTerm.trim();
    if (q.length < 2) {
      setSearchResults([]);
      return;
    }
    const timer = window.setTimeout(async () => {
      try {
        const res = await apiRequest<{ items: Equipment[] }>(
          `/equipment?search=${encodeURIComponent(q)}&page=1&page_size=6`
        );
        setSearchResults(res.items || []);
      } catch {
        setSearchResults([]);
      }
    }, 220);
    return () => window.clearTimeout(timer);
  }, [searchTerm]);

  const baseMeta = ROUTE_META[location.pathname] ??
    (location.pathname.startsWith("/equipment/")
      ? { section: "Monitoring", label: "Equipment Detail" }
      : { section: "Platform", label: "Workspace" });

  const todayLabel = new Date().toLocaleDateString("en-US", {
    weekday: "short",
    month: "short",
    day: "numeric",
    year: "numeric",
  });

  return (
    <>
      <header className="topbar">
        <div className="topbar-left">
          <button
            type="button"
            className="icon-btn mobile-only-btn"
            onClick={onOpenMobileMenu}
            aria-label="Open navigation menu"
          >
            <Menu size={18} />
          </button>
          <Breadcrumb
            items={[
              { label: "PreventIQ AI", to: "/overview" },
              { label: baseMeta.section },
              { label: baseMeta.label },
            ]}
          />
        </div>

        <div className="topbar-right">
          <div className="global-search">
            <Search
              size={14}
              style={{ position: "absolute", left: 11, top: "50%", transform: "translateY(-50%)", color: "var(--text-muted)" }}
            />
            <input
              type="text"
              className="global-search-input"
              placeholder="Search equipment or asset ID..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
            {searchResults.length > 0 && (
              <div className="global-search-results">
                {searchResults.map((eq) => (
                  <div
                    key={eq.id}
                    onClick={() => {
                      setSearchTerm("");
                      setSearchResults([]);
                      navigate(`/equipment/${eq.id}`);
                    }}
                    style={{
                      padding: "9px 12px",
                      borderBottom: "1px solid var(--border)",
                      cursor: "pointer",
                      fontSize: "0.82rem",
                    }}
                  >
                    <div style={{ fontWeight: 600 }}>{eq.asset_id} — {eq.name}</div>
                    <div style={{ fontSize: "0.74rem", color: "var(--text-secondary)" }}>
                      {eq.category} · {eq.location}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <span
            className="desktop-only"
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 5,
              fontSize: "0.78rem",
              color: "var(--text-secondary)",
              padding: "0 6px",
            }}
          >
            <Calendar size={13} />
            {todayLabel}
          </span>

          <button
            type="button"
            className="icon-btn"
            onClick={toggleTheme}
            title={`Switch to ${theme === "light" ? "dark" : "light"} mode`}
            aria-label="Toggle color theme"
          >
            {theme === "light" ? <Moon size={16} /> : <Sun size={16} />}
          </button>

          <button
            type="button"
            className="icon-btn"
            onClick={() => setShowHelp(true)}
            title="Platform Guide & Reliability Policy"
            aria-label="Help"
          >
            <HelpCircle size={16} />
          </button>

          <div style={{ position: "relative" }}>
            <button
              type="button"
              className="icon-btn"
              onClick={() => {
                setShowNotifs((v) => !v);
                setShowProfileMenu(false);
              }}
              aria-label="Notifications"
            >
              <Bell size={16} />
              {unreadCount > 0 && <span className="notif-dot" />}
            </button>

            {showNotifs && (
              <div className="dropdown-panel" style={{ width: 340, maxHeight: 390, overflowY: "auto" }}>
                <div
                  style={{
                    padding: "10px 14px",
                    borderBottom: "1px solid var(--border)",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                  }}
                >
                  <strong style={{ fontSize: "0.86rem" }}>Notifications ({unreadCount})</strong>
                  {unreadCount > 0 && (
                    <button type="button" className="btn btn-secondary btn-sm" onClick={onMarkAllRead}>
                      Mark all read
                    </button>
                  )}
                </div>
                {notifications.length === 0 ? (
                  <div style={{ padding: 18, textAlign: "center", color: "var(--text-secondary)", fontSize: "0.82rem" }}>
                    No equipment warnings or workflow alerts.
                  </div>
                ) : (
                  notifications.slice(0, 8).map((n) => (
                    <div
                      key={n.id}
                      onClick={() => {
                        setShowNotifs(false);
                        onNotificationClick(n);
                      }}
                      style={{
                        padding: "10px 14px",
                        borderBottom: "1px solid var(--border)",
                        cursor: "pointer",
                        background: n.is_read ? "transparent" : "var(--bg-subtle)",
                      }}
                    >
                      <div style={{ fontWeight: 600, fontSize: "0.82rem" }}>{n.title}</div>
                      <div style={{ fontSize: "0.76rem", color: "var(--text-secondary)", marginTop: 2 }}>{n.message}</div>
                    </div>
                  ))
                )}
              </div>
            )}
          </div>

          <div style={{ position: "relative" }}>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              style={{ height: 36 }}
              onClick={() => {
                setShowProfileMenu((v) => !v);
                setShowNotifs(false);
              }}
            >
              <UserCircle size={15} />
              <span className="desktop-only">{user?.full_name?.split(" ")[0] || "Account"}</span>
            </button>

            {showProfileMenu && (
              <div className="dropdown-panel" style={{ width: 220, padding: 6 }}>
                <div style={{ padding: "8px 10px", borderBottom: "1px solid var(--border)", marginBottom: 4 }}>
                  <div style={{ fontWeight: 600, fontSize: "0.84rem" }}>{user?.full_name}</div>
                  <div style={{ fontSize: "0.74rem", color: "var(--text-secondary)" }}>{user?.role?.name}</div>
                </div>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  style={{ width: "100%", justifyContent: "flex-start", border: "none" }}
                  onClick={() => {
                    setShowProfileMenu(false);
                    navigate("/profile");
                  }}
                >
                  <UserCircle size={14} /> My Profile
                </button>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  style={{ width: "100%", justifyContent: "flex-start", border: "none" }}
                  onClick={() => {
                    setShowProfileMenu(false);
                    navigate("/settings");
                  }}
                >
                  <Settings size={14} /> Settings
                </button>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  style={{ width: "100%", justifyContent: "flex-start", border: "none", color: "var(--danger)" }}
                  onClick={() => {
                    setShowProfileMenu(false);
                    onLogout();
                  }}
                >
                  <LogOut size={14} /> Sign Out
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      <Modal open={showHelp} title="PreventIQ AI — Evidence & Decision Reliability Guide" onClose={() => setShowHelp(false)}>
        <div style={{ display: "grid", gap: 10, fontSize: "0.86rem", color: "var(--text-secondary)" }}>
          <p style={{ margin: 0 }}>
            <strong style={{ color: "var(--text-primary)" }}>Measured vs. Estimated vs. Simulated:</strong> Sensor readings come directly from ingested telemetry. What-If scenarios and energy baselines clearly distinguish modeled estimates from verified operational measurements.
          </p>
          <p style={{ margin: 0 }}>
            <strong style={{ color: "var(--text-primary)" }}>Hypotheses vs. Confirmed Faults:</strong> AI failure investigations and causal pathways rank competing suspected causes with supporting and missing evidence. Human technician verification is required before confirming a fault.
          </p>
          <p style={{ margin: 0 }}>
            <strong style={{ color: "var(--text-primary)" }}>Offline Edge Mode:</strong> Edge gateways buffer sensor data and perform lightweight local threshold checks during WAN outages; full ML/SHAP and Copilot diagnostics resume upon cloud sync.
          </p>
        </div>
      </Modal>
    </>
  );
}
