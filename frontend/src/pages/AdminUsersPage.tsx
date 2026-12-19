import { useEffect, useState } from "react";
import { apiRequest, ApiError } from "../api/client";
import type { AccountStatus, RoleName, User } from "../types";

export function AdminUsersPage() {
  const [users, setUsers] = useState<User[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadUsers = async () => {
    try {
      const data = await apiRequest<User[]>("/users");
      setUsers(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load users.");
    }
  };

  useEffect(() => {
    void loadUsers();
  }, []);

  const updateUser = async (
    userId: number,
    payload: { role_name?: RoleName; account_status?: AccountStatus }
  ) => {
    setError("");
    setNotice("");
    try {
      await apiRequest<User>(`/users/${userId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      setNotice("User role/status updated.");
      await loadUsers();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Update failed.");
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">User &amp; Role Administration</h1>
          <p className="page-subtitle">
            Manage PREVENTIQ AI roles (Admin, Facility Manager, Technician) and account statuses.
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="card table-wrap">
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Email</th>
              <th>Department</th>
              <th>Role</th>
              <th>Account Status</th>
              <th>Last Login</th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id}>
                <td style={{ fontWeight: 600 }}>{u.full_name}</td>
                <td>{u.email}</td>
                <td>{u.department || "—"}</td>
                <td>
                  <select
                    className="select"
                    value={u.role.name}
                    onChange={(e) =>
                      void updateUser(u.id, { role_name: e.target.value as RoleName })
                    }
                    style={{ width: 170 }}
                  >
                    <option value="Admin">Admin</option>
                    <option value="Facility Manager">Facility Manager</option>
                    <option value="Technician">Technician</option>
                  </select>
                </td>
                <td>
                  <select
                    className="select"
                    value={u.account_status}
                    onChange={(e) =>
                      void updateUser(u.id, { account_status: e.target.value as AccountStatus })
                    }
                    style={{ width: 140 }}
                  >
                    <option value="active">active</option>
                    <option value="inactive">inactive</option>
                    <option value="suspended">suspended</option>
                    <option value="pending">pending</option>
                  </select>
                </td>
                <td>{u.last_login_at ? new Date(u.last_login_at).toLocaleString() : "Never"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
