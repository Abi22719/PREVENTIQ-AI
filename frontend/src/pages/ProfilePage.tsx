import { FormEvent, useState } from "react";
import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";

export function ProfilePage() {
  const { user, refreshProfile } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [department, setDepartment] = useState(user?.department || "");
  const [phone, setPhone] = useState(user?.phone || "");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const handleSaveProfile = async (e: FormEvent) => {
    e.preventDefault();
    setMsg("");
    setErr("");
    try {
      await apiRequest("/auth/me", {
        method: "PUT",
        body: JSON.stringify({ full_name: fullName, department, phone }),
      });
      await refreshProfile();
      setMsg("Profile updated successfully.");
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to update profile.");
    }
  };

  const handleChangePassword = async (e: FormEvent) => {
    e.preventDefault();
    setMsg("");
    setErr("");
    try {
      await apiRequest("/auth/me/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      setCurrentPassword("");
      setNewPassword("");
      setMsg("Password changed successfully.");
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to change password.");
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">User Profile &amp; Security</h1>
          <p className="page-subtitle">Manage your personal details, role status, and credentials.</p>
        </div>
      </div>

      {msg && <div className="alert alert-success">{msg}</div>}
      {err && <div className="alert alert-error">{err}</div>}

      <div className="grid grid-2">
        <div className="card">
          <h2 className="card-title">Account Summary</h2>
          <p style={{ fontSize: "0.9rem", color: "#475569" }}>
            <strong>Email:</strong> {user?.email}
            <br />
            <strong>Role:</strong> {user?.role.name} — {user?.role.description}
            <br />
            <strong>Account Status:</strong>{" "}
            <span className="badge badge-success">{user?.account_status}</span>
          </p>

          <form onSubmit={handleSaveProfile}>
            <div className="form-group">
              <label className="form-label">Full Name</label>
              <input
                className="input"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label">Department</label>
              <input
                className="input"
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label">Phone</label>
              <input
                className="input"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
              />
            </div>
            <button type="submit" className="btn btn-primary">
              Save Profile
            </button>
          </form>
        </div>

        <div className="card">
          <h2 className="card-title">Change Password</h2>
          <form onSubmit={handleChangePassword}>
            <div className="form-group">
              <label className="form-label">Current Password</label>
              <input
                type="password"
                className="input"
                required
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label">New Password</label>
              <input
                type="password"
                className="input"
                required
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
              />
            </div>
            <button type="submit" className="btn btn-secondary">
              Update Password
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
