import { FormEvent, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Wind } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../api/client";

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: { pathname?: string } })?.from?.pathname || "/overview";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login(email, password);
      navigate(from, { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to sign in.");
    } finally {
      setLoading(false);
    }
  };

  const fillDemo = (demoEmail: string, demoPwd: string) => {
    setEmail(demoEmail);
    setPassword(demoPwd);
  };

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="flex-row" style={{ marginBottom: 14 }}>
          <div className="brand-logo">
            <Wind size={18} />
          </div>
          <div>
            <h1 style={{ margin: 0, fontSize: "1.25rem" }}>PREVENTIQ AI</h1>
            <div style={{ fontSize: "0.8rem", color: "#64748b" }}>
              Sign in to your HVAC intelligence workspace
            </div>
          </div>
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label className="form-label">Email Address</label>
            <input
              type="email"
              className="input"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="manager@preventiq.ai"
            />
          </div>

          <div className="form-group">
            <label className="form-label">Password</label>
            <input
              type="password"
              className="input"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
            />
          </div>

          <button type="submit" className="btn btn-primary" style={{ width: "100%" }} disabled={loading}>
            {loading ? "Signing in..." : "Sign In"}
          </button>
        </form>

        <div style={{ marginTop: 14, fontSize: "0.85rem", display: "flex", justifyContent: "space-between" }}>
          <Link to="/register">Create account</Link>
          <Link to="/reset-password">Forgot password?</Link>
        </div>

        <div
          style={{
            marginTop: 18,
            paddingTop: 14,
            borderTop: "1px solid #e2e8f0",
            fontSize: "0.78rem",
            color: "#475569",
          }}
        >
          <div style={{ fontWeight: 600, marginBottom: 6 }}>Quick Demo Credentials (Dev Seed):</div>
          <div className="flex-row">
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => fillDemo("admin@preventiq.ai", "Admin@1234")}
            >
              Admin
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => fillDemo("manager@preventiq.ai", "Manager@1234")}
            >
              Facility Manager
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => fillDemo("tech@preventiq.ai", "Tech@1234")}
            >
              Technician
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
