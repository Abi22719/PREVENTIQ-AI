import { FormEvent, useEffect, useState } from "react";
import { Lock, Play, Plus } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type {
  EquipmentFeatureSummary,
  FeaturePreview,
  PreprocessingPipeline,
  PreprocessingRun,
  SensorUpload,
} from "../types";

export function PreprocessingPage() {
  const { hasRole } = useAuth();
  const canCreatePipeline = hasRole("Admin", "Facility Manager");

  const [pipelines, setPipelines] = useState<PreprocessingPipeline[]>([]);
  const [uploads, setUploads] = useState<SensorUpload[]>([]);
  const [runs, setRuns] = useState<PreprocessingRun[]>([]);
  const [selectedPipelineId, setSelectedPipelineId] = useState<number>(0);
  const [selectedUploadId, setSelectedUploadId] = useState<number>(0);
  const [runMode, setRunMode] = useState<"train" | "inference">("train");
  const [activeRun, setActiveRun] = useState<PreprocessingRun | null>(null);
  const [featurePreview, setFeaturePreview] = useState<FeaturePreview | null>(null);
  const [eqSummary, setEqSummary] = useState<EquipmentFeatureSummary | null>(null);

  // New pipeline state
  const [name, setName] = useState("AHU-5min-Standard-Features");
  const [missingStrategy, setMissingStrategy] = useState<"ffill" | "median" | "mean" | "zero" | "drop">("ffill");
  const [resampleRule, setResampleRule] = useState("5min");
  const [scalingMethod, setScalingMethod] = useState<"standard" | "minmax" | "robust" | "none">("standard");
  const [windowsText, setWindowsText] = useState("3,6");
  const [minQuality, setMinQuality] = useState(40);
  const [useCleaned, setUseCleaned] = useState(true);
  const [includeRoc, setIncludeRoc] = useState(true);
  const [includeTime, setIncludeTime] = useState(true);

  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadAll = async () => {
    try {
      const [pipes, ups, runList] = await Promise.all([
        apiRequest<PreprocessingPipeline[]>("/preprocessing/pipelines"),
        apiRequest<SensorUpload[]>("/ingestion/uploads"),
        apiRequest<PreprocessingRun[]>("/preprocessing/runs"),
      ]);
      const imported = ups.filter((u) => u.status.startsWith("imported"));
      setPipelines(pipes);
      setUploads(imported);
      setRuns(runList);
      if (pipes.length > 0 && selectedPipelineId === 0) setSelectedPipelineId(pipes[0].id);
      if (imported.length > 0 && selectedUploadId === 0) setSelectedUploadId(imported[0].id);
      if (runList.length > 0 && !activeRun) {
        await inspectRun(runList[0]);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load preprocessing workspace.");
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  const inspectRun = async (run: PreprocessingRun) => {
    setActiveRun(run);
    try {
      const [prev, sum] = await Promise.all([
        apiRequest<FeaturePreview>(`/preprocessing/runs/${run.id}/preview?limit=15`),
        apiRequest<EquipmentFeatureSummary>(`/preprocessing/equipment/${run.equipment_id}/summary`).catch(() => null),
      ]);
      setFeaturePreview(prev);
      setEqSummary(sum);
    } catch {
      setFeaturePreview(null);
    }
  };

  const handleCreatePipeline = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setNotice("");
    const windows = windowsText
      .split(",")
      .map((s) => parseInt(s.trim(), 10))
      .filter((n) => !Number.isNaN(n) && n >= 2);
    try {
      const created = await apiRequest<PreprocessingPipeline>("/preprocessing/pipelines", {
        method: "POST",
        body: JSON.stringify({
          name,
          description: "Causal HVAC time-series feature pipeline",
          config: {
            use_cleaned_data: useCleaned,
            min_quality_score: minQuality,
            missing_value_strategy: missingStrategy,
            resample_rule: resampleRule || null,
            aggregation_method: "mean",
            rolling_windows: windows.length > 0 ? windows : [3, 6],
            include_rate_of_change: includeRoc,
            include_time_features: includeTime,
            scaling_method: scalingMethod,
          },
        }),
      });
      setNotice(`Pipeline '${created.name}' created.`);
      setSelectedPipelineId(created.id);
      setName(`AHU-Pipeline-${Date.now().toString().slice(-4)}`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create pipeline.");
    }
  };

  const handleRunPipeline = async () => {
    if (!selectedPipelineId || !selectedUploadId) return;
    setError("");
    setNotice("");
    try {
      const run = await apiRequest<PreprocessingRun>("/preprocessing/run", {
        method: "POST",
        body: JSON.stringify({
          pipeline_id: selectedPipelineId,
          upload_id: selectedUploadId,
          mode: runMode,
          enforce_quality_gate: true,
        }),
      });
      setNotice(
        `Preprocessing run #${run.id} (${run.mode}) completed: ${run.output_rows} rows × ${run.feature_count} features.`
      );
      await loadAll();
      await inspectRun(run);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Pipeline execution failed.");
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">AI Data Preprocessing &amp; Feature Engineering</h1>
          <p className="page-subtitle">
            Build reusable, leakage-free HVAC time-series pipelines for training and inference without mutating original sensor records.
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="grid grid-2">
        {canCreatePipeline && (
          <div className="card">
            <h2 className="card-title">Create Reusable Pipeline</h2>
            <form onSubmit={handleCreatePipeline}>
              <div className="form-group">
                <label className="form-label">Pipeline Name</label>
                <input
                  className="input"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </div>
              <div className="grid grid-2" style={{ gap: 10 }}>
                <div className="form-group">
                  <label className="form-label">Missing Value Strategy</label>
                  <select
                    className="select"
                    value={missingStrategy}
                    onChange={(e) =>
                      setMissingStrategy(e.target.value as "ffill" | "median" | "mean" | "zero" | "drop")
                    }
                  >
                    <option value="ffill">Forward Fill (Causal)</option>
                    <option value="median">Median Impute</option>
                    <option value="mean">Mean Impute</option>
                    <option value="zero">Zero Fill</option>
                    <option value="drop">Drop Missing</option>
                  </select>
                </div>
                <div className="form-group">
                  <label className="form-label">Resample Window</label>
                  <select
                    className="select"
                    value={resampleRule}
                    onChange={(e) => setResampleRule(e.target.value)}
                  >
                    <option value="5min">5 minutes</option>
                    <option value="15min">15 minutes</option>
                    <option value="1h">1 hour</option>
                    <option value="">No resampling</option>
                  </select>
                </div>
                <div className="form-group">
                  <label className="form-label">Scaling Method</label>
                  <select
                    className="select"
                    value={scalingMethod}
                    onChange={(e) =>
                      setScalingMethod(e.target.value as "standard" | "minmax" | "robust" | "none")
                    }
                  >
                    <option value="standard">StandardScaler (z-score)</option>
                    <option value="minmax">MinMaxScaler [0, 1]</option>
                    <option value="robust">RobustScaler (median/IQR)</option>
                    <option value="none">No Scaling</option>
                  </select>
                </div>
                <div className="form-group">
                  <label className="form-label">Rolling Windows (comma-sep)</label>
                  <input
                    className="input"
                    value={windowsText}
                    onChange={(e) => setWindowsText(e.target.value)}
                  />
                </div>
              </div>
              <div className="flex-row" style={{ marginBottom: 12 }}>
                <label className="flex-row" style={{ fontSize: "0.85rem" }}>
                  <input
                    type="checkbox"
                    checked={useCleaned}
                    onChange={(e) => setUseCleaned(e.target.checked)}
                  />
                  Prefer Module 04 Cleaned Data
                </label>
                <label className="flex-row" style={{ fontSize: "0.85rem" }}>
                  <input
                    type="checkbox"
                    checked={includeRoc}
                    onChange={(e) => setIncludeRoc(e.target.checked)}
                  />
                  Rate of Change
                </label>
                <label className="flex-row" style={{ fontSize: "0.85rem" }}>
                  <input
                    type="checkbox"
                    checked={includeTime}
                    onChange={(e) => setIncludeTime(e.target.checked)}
                  />
                  Time Features
                </label>
              </div>
              <div className="form-group">
                <label className="form-label">Minimum Trust Quality Gate (0–100)</label>
                <input
                  type="number"
                  min={0}
                  max={100}
                  className="input"
                  value={minQuality}
                  onChange={(e) => setMinQuality(Number(e.target.value))}
                />
              </div>
              <button type="submit" className="btn btn-primary">
                <Plus size={16} /> Save Pipeline Config
              </button>
            </form>
          </div>
        )}

        <div className="card">
          <h2 className="card-title">Execute Pipeline (Training or Inference)</h2>
          <div className="form-group">
            <label className="form-label">Pipeline Configuration</label>
            <select
              className="select"
              value={selectedPipelineId}
              onChange={(e) => setSelectedPipelineId(Number(e.target.value))}
            >
              {pipelines.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.config.scaling_method}, {p.fitted_params ? "Fitted" : "Unfitted"})
                </option>
              ))}
            </select>
          </div>
          <div className="form-group">
            <label className="form-label">Dataset Upload</label>
            <select
              className="select"
              value={selectedUploadId}
              onChange={(e) => setSelectedUploadId(Number(e.target.value))}
            >
              {uploads.map((u) => (
                <option key={u.id} value={u.id}>
                  Upload #{u.id} — {u.original_filename} (Asset #{u.equipment_id})
                </option>
              ))}
            </select>
          </div>
          <div className="form-group">
            <label className="form-label">Execution Mode</label>
            <select
              className="select"
              value={runMode}
              onChange={(e) => setRunMode(e.target.value as "train" | "inference")}
            >
              <option value="train">Train (fits &amp; saves scaler parameters)</option>
              <option value="inference">Inference (reuses saved scaler, zero leakage)</option>
            </select>
          </div>
          <button
            className="btn btn-primary"
            disabled={!selectedPipelineId || !selectedUploadId}
            onClick={handleRunPipeline}
          >
            <Play size={16} /> Run Feature Pipeline
          </button>

          {runs.length > 0 && (
            <div style={{ marginTop: 18 }}>
              <div style={{ fontWeight: 600, fontSize: "0.88rem", marginBottom: 8 }}>
                Recent Pipeline Runs
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Run</th>
                      <th>Mode</th>
                      <th>Rows</th>
                      <th>Features</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {runs.slice(0, 5).map((r) => (
                      <tr key={r.id}>
                        <td>#{r.id}</td>
                        <td>
                          <span className="badge badge-info">{r.mode}</span>
                        </td>
                        <td>{r.output_rows}</td>
                        <td>{r.feature_count}</td>
                        <td>
                          <button
                            className="btn btn-secondary btn-sm"
                            onClick={() => void inspectRun(r)}
                          >
                            Inspect
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      </div>

      {activeRun && (
        <div className="card">
          <div className="flex-row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
            <div>
              <h2 className="card-title" style={{ margin: 0 }}>
                Run #{activeRun.id} Output &amp; Leakage Audit
              </h2>
              <div style={{ fontSize: "0.84rem", color: "#475569", marginTop: 4 }}>
                {activeRun.input_rows} input timestamps → {activeRun.output_rows} samples ×{" "}
                {activeRun.feature_count} engineered features • Quality score:{" "}
                {activeRun.quality_score_at_run ?? "N/A"}
              </div>
            </div>
            <span className="badge badge-success">
              <Lock size={12} style={{ marginRight: 4 }} />
              {activeRun.leakage_check_passed ? "Leakage Audit Passed" : "Leakage Warning"}
            </span>
          </div>

          {eqSummary && (
            <div className="alert alert-info">
              <strong>Equipment #{eqSummary.equipment_id} Feature Summary:</strong>{" "}
              {eqSummary.feature_count} features across {eqSummary.sample_count} samples (
              {eqSummary.time_range_start ? new Date(eqSummary.time_range_start).toLocaleString() : ""} →{" "}
              {eqSummary.time_range_end ? new Date(eqSummary.time_range_end).toLocaleString() : ""}).
            </div>
          )}

          <h3 style={{ fontSize: "0.95rem", marginBottom: 8 }}>
            Feature Metadata (First 20 Engineered Features)
          </h3>
          <div className="table-wrap" style={{ marginBottom: 16 }}>
            <table>
              <thead>
                <tr>
                  <th>Feature Name</th>
                  <th>Source Sensor</th>
                  <th>Category</th>
                  <th>Raw Mean ± Std</th>
                  <th>Scaled Range</th>
                </tr>
              </thead>
              <tbody>
                {activeRun.feature_metadata.slice(0, 20).map((f) => (
                  <tr key={f.name}>
                    <td>
                      <code>{f.name}</code>
                    </td>
                    <td>{f.source_sensor}</td>
                    <td>
                      <span className="badge badge-neutral">{f.category}</span>
                    </td>
                    <td>
                      {f.raw_mean} ± {f.raw_std}
                    </td>
                    <td>
                      [{f.scaled_min}, {f.scaled_max}]
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {featurePreview && featurePreview.rows.length > 0 && (
            <>
              <h3 style={{ fontSize: "0.95rem", marginBottom: 8 }}>
                Engineered Feature Matrix Preview (First 6 Columns)
              </h3>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      {featurePreview.columns.slice(0, 7).map((col) => (
                        <th key={col}>{col}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {featurePreview.rows.slice(0, 8).map((row, idx) => (
                      <tr key={idx}>
                        {featurePreview.columns.slice(0, 7).map((col) => (
                          <td key={col}>{String(row[col] ?? "")}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}
