import "@testing-library/jest-dom/vitest";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { AuthProvider } from "../context/AuthContext";
import { ProtectedRoute } from "../components/ProtectedRoute";
import { LoginPage } from "../pages/LoginPage";
import { EquipmentListPage } from "../pages/EquipmentListPage";
import { OverviewDashboardPage } from "../pages/OverviewDashboardPage";
import { CopilotPage } from "../pages/CopilotPage";
import { EdgeOfflinePage } from "../pages/EdgeOfflinePage";

describe("PREVENTIQ AI Frontend Integration Tests", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders LoginPage with PREVENTIQ AI branding and demo credential buttons", () => {
    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/login"]}>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    );
    expect(screen.getByText("PREVENTIQ AI")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Admin" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Facility Manager" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Technician" })).toBeInTheDocument();
  });

  it("redirects unauthenticated user from ProtectedRoute to /login", async () => {
    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/equipment"]}>
          <Routes>
            <Route path="/login" element={<div>Login Screen</div>} />
            <Route
              path="/equipment"
              element={
                <ProtectedRoute>
                  <div>Secret Dashboard</div>
                </ProtectedRoute>
              }
            />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    );
    await waitFor(() => {
      expect(screen.getByText("Login Screen")).toBeInTheDocument();
    });
  });

  it("blocks Technician from Admin-only route and displays Access Restricted", async () => {
    localStorage.setItem("preventiq_access_token", "fake-token");
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          id: 3,
          email: "tech@preventiq.ai",
          full_name: "Jordan Vance",
          role: { id: 3, name: "Technician", description: "Field Tech" },
          account_status: "active",
          is_email_verified: true,
          created_at: "2026-12-19T00:00:00Z",
          updated_at: "2026-12-19T00:00:00Z",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/admin/users"]}>
          <Routes>
            <Route
              path="/admin/users"
              element={
                <ProtectedRoute allowedRoles={["Admin"]}>
                  <div>Admin Users Console</div>
                </ProtectedRoute>
              }
            />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Access Restricted")).toBeInTheDocument();
    });
  });

  it("renders EquipmentListPage data and allows Facility Manager to register equipment", async () => {
    localStorage.setItem("preventiq_access_token", "fake-fm-token");
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: 2,
              email: "manager@preventiq.ai",
              full_name: "Priya Nair",
              role: { id: 2, name: "Facility Manager", description: "Facilities" },
              account_status: "active",
              is_email_verified: true,
              created_at: "2026-12-19T00:00:00Z",
              updated_at: "2026-12-19T00:00:00Z",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(
        new Response(
          JSON.stringify({
            items: [
              {
                id: 1,
                asset_id: "AHU-BLDG1-01",
                name: "Main Tower North Supply AHU-01",
                category: "AHU",
                manufacturer: "Trane",
                model: "CSAA-040",
                location: "Building A Roof",
                installation_date: "2023-05-14",
                operating_status: "operational",
                is_archived: false,
                created_at: "2026-12-19T00:00:00Z",
                updated_at: "2026-12-19T00:00:00Z",
                component_count: 6,
                upload_count: 1,
                latest_quality_score: 94.5,
              },
            ],
            total: 1,
            page: 1,
            page_size: 10,
            total_pages: 1,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      );
    });

    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/equipment"]}>
          <Routes>
            <Route
              path="/equipment"
              element={
                <ProtectedRoute>
                  <EquipmentListPage />
                </ProtectedRoute>
              }
            />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("AHU-BLDG1-01")).toBeInTheDocument();
      expect(screen.getByText("Main Tower North Supply AHU-01")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Register Equipment/i })).toBeInTheDocument();
    });
  });

  it("renders redesigned OverviewDashboardPage with KPI cards and charts cleanly", async () => {
    localStorage.setItem("preventiq_access_token", "fake-tech-token");
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: 1,
              email: "admin@preventiq.ai",
              full_name: "System Administrator",
              role: { id: 1, name: "Admin", description: "Admin" },
              account_status: "active",
              is_email_verified: true,
              created_at: "2026-12-19T00:00:00Z",
              updated_at: "2026-12-19T00:00:00Z",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.includes("/equipment?")) {
        return Promise.resolve(
          new Response(JSON.stringify({ items: [], total: 0, page: 1, page_size: 50, total_pages: 1 }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          })
        );
      }
      return Promise.resolve(
        new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } })
      );
    });

    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/overview"]}>
          <Routes>
            <Route path="/overview" element={<OverviewDashboardPage />} />
            <Route path="/copilot" element={<CopilotPage />} />
            <Route path="/edge-monitoring" element={<EdgeOfflinePage />} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    );

    await waitFor(() => {
      expect(screen.getByText(/Good Morning, Administrator/i)).toBeInTheDocument();
      expect(screen.getByText("Total Equipment")).toBeInTheDocument();
      expect(screen.getByText("Equipment Health Overview")).toBeInTheDocument();
    });
  });
});
