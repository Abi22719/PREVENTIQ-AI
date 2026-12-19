import React from "react";
import { Navigate, useLocation } from "react-router-dom";
import { ShieldAlert } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import type { RoleName } from "../types";

interface ProtectedRouteProps {
  children: React.ReactNode;
  allowedRoles?: RoleName[];
}

export function ProtectedRoute({ children, allowedRoles }: ProtectedRouteProps) {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div style={{ padding: 48, textAlign: "center", color: "#475569" }}>
        Verifying PREVENTIQ AI session...
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (allowedRoles && !allowedRoles.includes(user.role.name)) {
    return (
      <div className="card" style={{ maxWidth: 520, margin: "48px auto", textAlign: "center" }}>
        <ShieldAlert size={40} color="#dc2626" style={{ marginBottom: 10 }} />
        <h2 style={{ margin: "0 0 8px" }}>Access Restricted</h2>
        <p style={{ color: "#475569", margin: 0 }}>
          Your role (<strong>{user.role.name}</strong>) does not have permission to view this page.
          Required role(s): {allowedRoles.join(", ")}.
        </p>
      </div>
    );
  }

  return <>{children}</>;
}
