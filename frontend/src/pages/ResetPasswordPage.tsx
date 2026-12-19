import { FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { KeyRound } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";

export function ResetPasswordPage() {
  const [email, setEmail] = useState("");
  const [token, setToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [previewToken, setPreviewToken] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const handleRequestReset = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setMessage("");
    try {
      const res = await apiRequest<{ message: string; reset_token_preview?: string }>(
        "/auth/password-reset/request",
        { method: "POST", body: JSON.stringify({ email }) },
        false
      );
      setMessage(res.message);
      if (res.reset_token_preview) {
        setPreviewToken(res.reset_token_preview);
        setToken(res.reset_token_preview);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to request password reset.");
    }
  };

  const handleConfirmReset = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setMessage("");
    try {
      const res = await apiRequest<{ message: string }>(
        "/auth/password-reset/confirm",
        { method: "POST", body: JSON.stringify({ token, new_password: newPassword }) },
        false
      );
      setMessage(res.message + " You can now sign in.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to reset password.");
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-card" style={{ maxWidth: 480 }}>
        <div className="flex-row" style={{ marginBottom: 14 }}>
          <KeyRound size={22} color="#0284c7" />
          <h1 style={{ margin: 0, fontSize: "1.2rem" }}>Password Reset</h1>
        </div>

        {error && <div className="alert alert-error">{error}</div>}
        {message && <div className="alert alert-success">{message}</div>}
        {previewToken && (
          <div className="alert alert-info">
            Development Reset Token issued: <code>{previewToken}</code>
          </div>
        )}

        <form onSubmit={handleRequestReset} style={{ marginBottom: 18 }}>
          <div className="form-group">
            <label className="form-label">1. Request Reset Token by Email</label>
            <div className="flex-row">
              <input
                type="email"
                className="input"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="user@preventiq.ai"
                style={{ flex: 1 }}
              />
              <button type="submit" className="btn btn-secondary">
                Send Token
              </button>
            </div>
          </div>
        </form>

        <form onSubmit={handleConfirmReset}>
          <div className="form-group">
            <label className="form-label">2. Reset Token</label>
            <input
              type="text"
              className="input"
              required
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="Paste reset token"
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
          <button type="submit" className="btn btn-primary" style={{ width: "100%" }}>
            Confirm Password Reset
          </button>
        </form>

        <div style={{ marginTop: 14, fontSize: "0.85rem", textAlign: "center" }}>
          <Link to="/login">Back to Sign In</Link>
        </div>
      </div>
    </div>
  );
}
