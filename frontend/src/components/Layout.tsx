import { useEffect, useState } from "react";
import { Outlet, useNavigate } from "react-router-dom";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { PlatformNotification } from "../types";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";

export function Layout() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const [notifications, setNotifications] = useState<PlatformNotification[]>([]);
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const loadNotifications = async () => {
    try {
      const data = await apiRequest<PlatformNotification[]>("/notifications");
      setNotifications(Array.isArray(data) ? data : []);
    } catch {
      // ignore transient notification poll errors
    }
  };

  useEffect(() => {
    void loadNotifications();
  }, []);

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const handleNotificationClick = async (n: PlatformNotification) => {
    if (!n.is_read) {
      try {
        await apiRequest(`/notifications/${n.id}/read`, { method: "POST" });
        await loadNotifications();
      } catch {
        // ignore
      }
    }
    if (n.link_path) navigate(n.link_path);
  };

  const handleMarkAllRead = async () => {
    try {
      await apiRequest("/notifications/read-all", { method: "POST" });
      await loadNotifications();
    } catch {
      // ignore
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="app-shell">
      <Sidebar
        collapsed={collapsed}
        mobileOpen={mobileOpen}
        onToggleCollapse={() => setCollapsed((c) => !c)}
        onCloseMobile={() => setMobileOpen(false)}
        onLogout={() => void handleLogout()}
      />

      <div className={`main-area ${collapsed ? "sidebar-collapsed" : ""}`}>
        <Topbar
          notifications={notifications}
          unreadCount={unreadCount}
          onNotificationClick={(n) => void handleNotificationClick(n)}
          onMarkAllRead={() => void handleMarkAllRead()}
          onOpenMobileMenu={() => setMobileOpen(true)}
          onLogout={() => void handleLogout()}
        />
        <main className="page-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
