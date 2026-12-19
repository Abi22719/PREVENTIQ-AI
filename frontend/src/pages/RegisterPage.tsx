import { FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Wind } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../api/client";

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [roleName, setRoleName] = useState<"Technician" | "Facility Manager">("Technician");
  const [department, setDepartment] = useState("");
  const [phone, setPhone] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setSuccess("");
    setLoading(true);
    try {
      await register({
        email,
        full_name: fullName,
        password,
        role_name: roleName,
        department: department || undefined,
        phone: phone || undefined,
      });
      setSuccess("Registration successful! Redirecting to sign in...");
      setTimeout(() => navigate("/login"), 1200);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Registration failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-card" style={{ maxWidth: 480 }}>
        <div className="flex-row" style={{ marginBottom: 14 }}>
          <div className="brand-logo">
            <Wind size={18} />
          </div>
          <div>
            <h1 style={{ margin: 0, fontSize: "1.25rem" }}>Create PREVENTIQ AI Account</h1>
            <div style={{ fontSize: "0.8rem", color: "#64748b" }}>
              Register as a Facility Manager or HVAC Technician
            </div>
          </div>
        </div>

        {error && <div className="alert alert-error">{error}</div>}
        {success && <div className="alert alert-success">{success}</div>}

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label className="form-label">Full Name</label>
            <input
              type="text"
              className="input"
              required
              minLength={2}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
            />
          </div>
          <div className="form-group">
            <label className="form-label">Work Email</label>
            <input
              type="email"
              className="input"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <div className="form-group">
            <label className="form-label">Role</label>
            <select
              className="select"
              value={roleName}
              onChange={(e) => setRoleName(e.target.value as "Technician" | "Facility Manager")}
            >
              <option value="Technician">Technician</option>
              <option value="Facility Manager">Facility Manager</option>
            </select>
          </div>
          <div className="grid grid-2" style={{ gap: 10 }}>
            <div className="form-group">
              <label className="form-label">Department</label>
              <input
                type="text"
                className="input"
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
                placeholder="HVAC Maintenance"
              />
            </div>
            <div className="form-group">
              <label className="form-label">Phone</label>
              <input
                type="text"
                className="input"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+1-555-0100"
              />
            </div>
          </div>
          <div className="form-group">
            <label className="form-label">
              Password (min 8 chars, uppercase, lowercase, and digit)
            </label>
            <input
              type="password"
              className="input"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>

          <button type="submit" className="btn btn-primary" style={{ width: "100%" }} disabled={loading}>
            {loading ? "Creating account..." : "Create Account"}
          </button>
        </form>

        <div style={{ marginTop: 14, fontSize: "0.85rem", textAlign: "center" }}>
          Already registered? <Link to="/login">Sign in</Link>
        </div>
      </div>
    </div>
  );
}
