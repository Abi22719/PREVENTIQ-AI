import { useState } from "react";
import { NavLink } from "react-router-dom";
import {
  Activity,
  Bot,
  Box,
  BrainCircuit,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  Cpu,
  Database,
  Eye,
  FileSearch,
  FileText,
  GitBranch,
  GitCompare,
  GitMerge,
  HelpCircle,
  History,
  LayoutDashboard,
  Leaf,
  LogOut,
  Network,
  Play,
  Radio,
  RefreshCw,
  Scale,
  Settings,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  TrendingUp,
  UserCircle,
  Users,
  Wind,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import type { RoleName } from "../types";
import { StatusBadge } from "./ui";

interface NavItem {
  to: string;
  label: string;
  icon: React.ReactNode;
  roles?: RoleName[];
}

export function Sidebar({
  collapsed,
  mobileOpen,
  onToggleCollapse,
  onCloseMobile,
  onLogout,
}: {
  collapsed: boolean;
  mobileOpen: boolean;
  onToggleCollapse: () => void;
  onCloseMobile: () => void;
  onLogout: () => void;
}) {
  const { user, hasRole } = useAuth();
  const [pipelineOpen, setPipelineOpen] = useState(false);

  const sections: Array<{ label: string; items: NavItem[] }> = [
    {
      label: "OVERVIEW",
      items: [{ to: "/overview", label: "Dashboard", icon: <LayoutDashboard size={17} /> }],
    },
    {
      label: "MONITORING",
      items: [
        { to: "/equipment", label: "Equipment Monitoring", icon: <Cpu size={17} /> },
        { to: "/sensor-diagnostics", label: "Sensor Diagnostics", icon: <Activity size={17} /> },
        { to: "/early-warnings", label: "Early Warning Center", icon: <ShieldAlert size={17} /> },
      ],
    },
    {
      label: "INTELLIGENCE",
      items: [
        { to: "/investigation-agent", label: "AI Failure Investigation", icon: <FileSearch size={17} /> },
        { to: "/what-if", label: "What-If Decision Intelligence", icon: <GitCompare size={17} /> },
        { to: "/health-history", label: "Equipment Health History", icon: <History size={17} /> },
        { to: "/energy-carbon", label: "Energy & Carbon", icon: <Leaf size={17} /> },
      ],
    },
    {
      label: "ASSISTANCE",
      items: [{ to: "/copilot", label: "Technician AI Copilot", icon: <Bot size={17} /> }],
    },
    {
      label: "INFRASTRUCTURE",
      items: [{ to: "/edge-monitoring", label: "Edge & Offline Monitoring", icon: <Radio size={17} /> }],
    },
    {
      label: "MANAGEMENT",
      items: [
        { to: "/operations", label: "Maintenance Management", icon: <ClipboardList size={17} /> },
        { to: "/reports", label: "Reports & Analytics", icon: <FileText size={17} /> },
        { to: "/settings", label: "Settings", icon: <Settings size={17} /> },
      ],
    },
  ];

  const pipelineItems: NavItem[] = [
    { to: "/ingestion", label: "Sensor Data Ingestion", icon: <Database size={16} /> },
    { to: "/quality", label: "Sensor Trust Engine", icon: <ShieldCheck size={16} /> },
    { to: "/preprocessing", label: "AI Feature Pipeline", icon: <Sliders size={16} /> },
    { to: "/fault-detection", label: "Fault Detection (ML)", icon: <BrainCircuit size={16} /> },
    { to: "/classification", label: "Open-Set Investigation", icon: <HelpCircle size={16} /> },
    { to: "/forecasting", label: "Forecasting & RUL", icon: <TrendingUp size={16} /> },
    { to: "/explainability", label: "SHAP Explainability", icon: <Eye size={16} /> },
    { to: "/causal", label: "Causal Investigation", icon: <GitBranch size={16} /> },
    { to: "/bayesian", label: "Bayesian Diagnosis", icon: <GitMerge size={16} /> },
    { to: "/knowledge-graph", label: "Knowledge Graph", icon: <Network size={16} /> },
    { to: "/digital-twin", label: "Digital Twin", icon: <Box size={16} /> },
    { to: "/simulator", label: "Counterfactual Sim", icon: <Play size={16} /> },
    { to: "/calibration", label: "Calibration & Validation", icon: <CheckCircle2 size={16} /> },
    { to: "/optimizer", label: "Maintenance Optimizer", icon: <Scale size={16} /> },
    { to: "/learning", label: "Continuous Learning", icon: <RefreshCw size={16} /> },
    { to: "/audit-logs", label: "Audit Trail", icon: <Shield size={16} />, roles: ["Admin", "Facility Manager"] },
    { to: "/admin/users", label: "Users & Roles", icon: <Users size={16} />, roles: ["Admin"] },
  ];

  const initials = (user?.full_name || "PA")
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <>
      {mobileOpen && <div className="sidebar-backdrop" onClick={onCloseMobile} />}
      <aside className={`sidebar ${collapsed ? "collapsed" : ""} ${mobileOpen ? "mobile-open" : ""}`}>
        <div className="sidebar-header">
          <div className="brand">
            <div className="brand-logo">
              <Wind size={18} />
            </div>
            {!collapsed && (
              <div className="brand-text">
                <div className="brand-title">PREVENTIQ AI</div>
                <div className="brand-sub">Intelligent Maintenance Platform</div>
              </div>
            )}
          </div>
          <button
            type="button"
            className="icon-btn desktop-only"
            style={{ width: 28, height: 28, background: "rgba(255,255,255,0.06)", borderColor: "rgba(255,255,255,0.1)", color: "#CBD5E1" }}
            onClick={onToggleCollapse}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight size={15} /> : <ChevronLeft size={15} />}
          </button>
          <button
            type="button"
            className="icon-btn mobile-only-btn"
            style={{ width: 28, height: 28, background: "rgba(255,255,255,0.06)", borderColor: "rgba(255,255,255,0.1)", color: "#CBD5E1" }}
            onClick={onCloseMobile}
            aria-label="Close navigation"
          >
            <X size={15} />
          </button>
        </div>

        <nav className="sidebar-scroll" aria-label="Primary Navigation">
          {sections.map((section) => (
            <div key={section.label}>
              <div className="nav-section-label">{collapsed ? section.label.slice(0, 3) : section.label}</div>
              {section.items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  onClick={onCloseMobile}
                  title={collapsed ? item.label : undefined}
                  className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
                >
                  {item.icon}
                  {!collapsed && <span>{item.label}</span>}
                </NavLink>
              ))}
            </div>
          ))}

          {!collapsed && (
            <div style={{ marginTop: 8 }}>
              <button
                type="button"
                className="nav-group-toggle"
                onClick={() => setPipelineOpen((o) => !o)}
              >
                <span>ENGINEERING &amp; ML LAB</span>
                {pipelineOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
              </button>
              {pipelineOpen && (
                <div style={{ paddingLeft: 4 }}>
                  {pipelineItems.map((item) => {
                    if (item.roles && !hasRole(...item.roles)) return null;
                    return (
                      <NavLink
                        key={item.to}
                        to={item.to}
                        onClick={onCloseMobile}
                        className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
                        style={{ fontSize: "0.8rem", padding: "6px 10px" }}
                      >
                        {item.icon}
                        <span>{item.label}</span>
                      </NavLink>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </nav>

        <div className="sidebar-footer">
          {!collapsed ? (
            <>
              <NavLink to="/profile" onClick={onCloseMobile} className="sidebar-user" style={{ textDecoration: "none" }}>
                <div className="avatar-circle">{initials}</div>
                <div style={{ minWidth: 0, flex: 1 }}>
                  <div style={{ color: "#F8FAFC", fontSize: "0.82rem", fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {user?.full_name || "Operator"}
                  </div>
                  <div style={{ marginTop: 2 }}>
                    <StatusBadge status={user?.role?.name || "Operator"} tone="info" />
                  </div>
                </div>
              </NavLink>
              <button
                type="button"
                onClick={onLogout}
                className="nav-link"
                style={{ width: "100%", border: "none", background: "transparent", cursor: "pointer", color: "#94A3B8" }}
              >
                <LogOut size={16} />
                <span>Sign Out</span>
              </button>
            </>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 8 }}>
              <NavLink to="/profile" title="Profile" className="nav-link" style={{ padding: 8 }}>
                <UserCircle size={18} />
              </NavLink>
              <button
                type="button"
                onClick={onLogout}
                title="Sign Out"
                className="nav-link"
                style={{ padding: 8, border: "none", background: "transparent", cursor: "pointer" }}
              >
                <LogOut size={17} />
              </button>
            </div>
          )}
        </div>
      </aside>
    </>
  );
}
