import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { ToastProvider } from "./context/ToastContext";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { Layout } from "./components/Layout";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { ResetPasswordPage } from "./pages/ResetPasswordPage";
import { ProfilePage } from "./pages/ProfilePage";
import { AdminUsersPage } from "./pages/AdminUsersPage";
import { EquipmentListPage } from "./pages/EquipmentListPage";
import { EquipmentDetailPage } from "./pages/EquipmentDetailPage";
import { IngestionPage } from "./pages/IngestionPage";
import { QualityEnginePage } from "./pages/QualityEnginePage";
import { PreprocessingPage } from "./pages/PreprocessingPage";
import { FaultDetectionPage } from "./pages/FaultDetectionPage";
import { OpenSetInvestigationPage } from "./pages/OpenSetInvestigationPage";
import { ForecastingPage } from "./pages/ForecastingPage";
import { ExplainabilityPage } from "./pages/ExplainabilityPage";
import { CausalInvestigationPage } from "./pages/CausalInvestigationPage";
import { BayesianDiagnosisPage } from "./pages/BayesianDiagnosisPage";
import { KnowledgeGraphPage } from "./pages/KnowledgeGraphPage";
import { DigitalTwinPage } from "./pages/DigitalTwinPage";
import { CounterfactualSimulatorPage } from "./pages/CounterfactualSimulatorPage";
import { CalibrationValidationPage } from "./pages/CalibrationValidationPage";
import { MaintenanceOptimizerPage } from "./pages/MaintenanceOptimizerPage";
import { MaintenanceOperationsPage } from "./pages/MaintenanceOperationsPage";
import { ContinuousLearningPage } from "./pages/ContinuousLearningPage";
import { AuditLogsPage } from "./pages/AuditLogsPage";
import { OverviewDashboardPage } from "./pages/OverviewDashboardPage";
import { InvestigationAgentPage } from "./pages/InvestigationAgentPage";
import { WhatIfDecisionPage } from "./pages/WhatIfDecisionPage";
import { EnergyCarbonPage } from "./pages/EnergyCarbonPage";
import { SensorDiagnosticsPage } from "./pages/SensorDiagnosticsPage";
import { EquipmentHealthHistoryPage } from "./pages/EquipmentHealthHistoryPage";
import { EarlyWarningPage } from "./pages/EarlyWarningPage";
import { CopilotPage } from "./pages/CopilotPage";
import { EdgeOfflinePage } from "./pages/EdgeOfflinePage";
import { ReportsSettingsPage } from "./pages/ReportsSettingsPage";

export function App() {
  return (
    <ThemeProvider>
      <ToastProvider>
        <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />

          <Route
            path="/"
            element={
              <ProtectedRoute>
                <Layout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="/overview" replace />} />
            <Route path="overview" element={<OverviewDashboardPage />} />
            <Route path="equipment" element={<EquipmentListPage />} />
            <Route path="equipment/:id" element={<EquipmentDetailPage />} />
            <Route path="investigation-agent" element={<InvestigationAgentPage />} />
            <Route path="what-if" element={<WhatIfDecisionPage />} />
            <Route path="energy-carbon" element={<EnergyCarbonPage />} />
            <Route path="sensor-diagnostics" element={<SensorDiagnosticsPage />} />
            <Route path="health-history" element={<EquipmentHealthHistoryPage />} />
            <Route path="early-warnings" element={<EarlyWarningPage />} />
            <Route path="copilot" element={<CopilotPage />} />
            <Route path="edge-monitoring" element={<EdgeOfflinePage />} />
            <Route path="reports" element={<ReportsSettingsPage mode="reports" />} />
            <Route path="settings" element={<ReportsSettingsPage mode="settings" />} />
            <Route path="ingestion" element={<IngestionPage />} />
            <Route path="quality" element={<QualityEnginePage />} />
            <Route path="preprocessing" element={<PreprocessingPage />} />
            <Route path="fault-detection" element={<FaultDetectionPage />} />
            <Route path="classification" element={<OpenSetInvestigationPage />} />
            <Route path="forecasting" element={<ForecastingPage />} />
            <Route path="explainability" element={<ExplainabilityPage />} />
            <Route path="causal" element={<CausalInvestigationPage />} />
            <Route path="bayesian" element={<BayesianDiagnosisPage />} />
            <Route path="knowledge-graph" element={<KnowledgeGraphPage />} />
            <Route path="digital-twin" element={<DigitalTwinPage />} />
            <Route path="simulator" element={<CounterfactualSimulatorPage />} />
            <Route path="calibration" element={<CalibrationValidationPage />} />
            <Route path="optimizer" element={<MaintenanceOptimizerPage />} />
            <Route path="operations" element={<MaintenanceOperationsPage />} />
            <Route path="learning" element={<ContinuousLearningPage />} />
            <Route path="profile" element={<ProfilePage />} />
            <Route
              path="audit-logs"
              element={
                <ProtectedRoute allowedRoles={["Admin", "Facility Manager"]}>
                  <AuditLogsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="admin/users"
              element={
                <ProtectedRoute allowedRoles={["Admin"]}>
                  <AdminUsersPage />
                </ProtectedRoute>
              }
            />
          </Route>

          <Route path="*" element={<Navigate to="/equipment" replace />} />
        </Routes>
      </BrowserRouter>
        </AuthProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}

export default App;
