import { FormEvent, useEffect, useState } from "react";
import { CheckCircle2, FileSpreadsheet, Upload } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import type {
  EquipmentListResponse,
  EquipmentSummary,
  IngestionPreview,
  SensorReading,
  SensorUpload,
} from "../types";

export function IngestionPage() {
  const [equipmentList, setEquipmentList] = useState<EquipmentSummary[]>([]);
  const [selectedEquipmentId, setSelectedEquipmentId] = useState<number>(0);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<IngestionPreview | null>(null);
  const [uploads, setUploads] = useState<SensorUpload[]>([]);
  const [selectedUploadId, setSelectedUploadId] = useState<number | null>(null);
  const [records, setRecords] = useState<SensorReading[]>([]);
  const [recordFilter, setRecordFilter] = useState<"all" | "valid" | "invalid">("all");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  const loadInitial = async () => {
    try {
      const [eqRes, upRes] = await Promise.all([
        apiRequest<EquipmentListResponse>("/equipment?page_size=50"),
        apiRequest<SensorUpload[]>("/ingestion/uploads"),
      ]);
      setEquipmentList(eqRes.items);
      if (eqRes.items.length > 0 && selectedEquipmentId === 0) {
        setSelectedEquipmentId(eqRes.items[0].id);
      }
      setUploads(upRes);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load ingestion workspace.");
    }
  };

  useEffect(() => {
    void loadInitial();
  }, []);

  const loadRecords = async (uploadId: number, filterMode: "all" | "valid" | "invalid") => {
    const params = new URLSearchParams({ page: "1", page_size: "50" });
    if (filterMode === "valid") params.set("valid_only", "true");
    if (filterMode === "invalid") params.set("valid_only", "false");
    try {
      const pageData = await apiRequest<{ items: SensorReading[] }>(
        `/ingestion/uploads/${uploadId}/records?${params.toString()}`
      );
      setRecords(pageData.items);
      setSelectedUploadId(uploadId);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load processed records.");
    }
  };

  const handlePreview = async (e: FormEvent) => {
    e.preventDefault();
    if (!file || !selectedEquipmentId) return;
    setError("");
    setNotice("");
    setBusy(true);
    try {
      const form = new FormData();
      form.append("equipment_id", String(selectedEquipmentId));
      form.append("file", file);
      const res = await apiRequest<IngestionPreview>("/ingestion/preview", {
        method: "POST",
        body: form,
      });
      setPreview(res);
      await loadInitial();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Preview failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmImport = async () => {
    if (!preview) return;
    setError("");
    setNotice("");
    setBusy(true);
    try {
      const imported = await apiRequest<SensorUpload>(
        `/ingestion/import/${preview.preview_upload_id}`,
        { method: "POST" }
      );
      setNotice(
        `Dataset '${imported.original_filename}' imported (${imported.row_count_valid} valid, ${imported.row_count_invalid} flagged invalid/duplicate readings preserved).`
      );
      setPreview(null);
      setFile(null);
      await loadInitial();
      await loadRecords(imported.id, "all");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Import failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Intelligent Sensor Data Ingestion</h1>
          <p className="page-subtitle">
            Upload CSV or JSON HVAC telemetry, auto-detect sensors &amp; units, preview validation flags, and store raw &amp; processed data separately.
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="card">
        <h2 className="card-title">Upload &amp; Preview Dataset</h2>
        <form onSubmit={handlePreview} className="grid grid-3" style={{ alignItems: "end" }}>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Target Equipment Asset</label>
            <select
              className="select"
              value={selectedEquipmentId}
              onChange={(e) => setSelectedEquipmentId(Number(e.target.value))}
            >
              {equipmentList.map((eq) => (
                <option key={eq.id} value={eq.id}>
                  {eq.asset_id} — {eq.name}
                </option>
              ))}
            </select>
          </div>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">CSV or JSON File (max 25 MB)</label>
            <input
              type="file"
              accept=".csv,.json"
              className="input"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              required
            />
          </div>
          <div>
            <button type="submit" className="btn btn-primary" disabled={busy || !file}>
              <Upload size={16} />
              {busy ? "Analyzing..." : "Preview & Validate"}
            </button>
          </div>
        </form>
      </div>

      {preview && (
        <div className="card">
          <div className="flex-row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
            <div>
              <h2 className="card-title" style={{ margin: 0 }}>
                Pre-Import Validation Preview: {preview.original_filename}
              </h2>
              <div style={{ fontSize: "0.85rem", color: "#475569", marginTop: 4 }}>
                Equipment: <strong>{preview.equipment_name}</strong> • Timestamp column:{" "}
                <code>{preview.detected_timestamp_column || "None"}</code>
              </div>
            </div>
            <button
              className="btn btn-primary"
              disabled={!preview.can_import || busy}
              onClick={handleConfirmImport}
            >
              <CheckCircle2 size={16} />
              Confirm &amp; Import Readings
            </button>
          </div>

          {preview.errors.map((errMsg, idx) => (
            <div key={idx} className="alert alert-error">
              {errMsg}
            </div>
          ))}
          {preview.warnings.map((wMsg, idx) => (
            <div key={idx} className="alert alert-warning">
              {wMsg}
            </div>
          ))}

          <div className="grid grid-4" style={{ marginBottom: 14 }}>
            <div className="kpi-card">
              <div className="kpi-label">Raw Rows</div>
              <div className="kpi-value">{preview.row_count_raw}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Valid Readings</div>
              <div className="kpi-value" style={{ color: "#059669" }}>
                {preview.reading_count_valid}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Invalid / Flagged</div>
              <div className="kpi-value" style={{ color: "#d97706" }}>
                {preview.reading_count_invalid}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Duplicates / Missing TS</div>
              <div className="kpi-value">
                {preview.reading_count_duplicates} / {preview.missing_timestamps_count}
              </div>
            </div>
          </div>

          <h3 style={{ fontSize: "0.95rem", marginBottom: 8 }}>Detected Columns &amp; Units</h3>
          <div className="table-wrap" style={{ marginBottom: 16 }}>
            <table>
              <thead>
                <tr>
                  <th>Column</th>
                  <th>Role</th>
                  <th>HVAC Sensor Type</th>
                  <th>Detected Unit</th>
                  <th>Confidence</th>
                  <th>Valid / Invalid</th>
                </tr>
              </thead>
              <tbody>
                {preview.detected_columns.map((c) => (
                  <tr key={c.column_name}>
                    <td>
                      <code>{c.column_name}</code>
                    </td>
                    <td>{c.role}</td>
                    <td>{c.sensor_type || "—"}</td>
                    <td>{c.detected_unit || "—"}</td>
                    <td>{(c.confidence * 100).toFixed(0)}%</td>
                    <td>
                      {c.valid_count} / {c.invalid_count}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {preview.sample_rows.length > 0 && (
            <>
              <h3 style={{ fontSize: "0.95rem", marginBottom: 8 }}>Sample Rows (First 5)</h3>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      {Object.keys(preview.sample_rows[0]).map((k) => (
                        <th key={k}>{k}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {preview.sample_rows.slice(0, 5).map((r, i) => (
                      <tr key={i}>
                        {Object.keys(preview.sample_rows[0]).map((k) => (
                          <td key={k}>{String(r[k] ?? "")}</td>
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

      <div className="card">
        <h2 className="card-title">Upload History &amp; Processing Status</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Filename</th>
                <th>Equipment</th>
                <th>Format / Size</th>
                <th>Status</th>
                <th>Valid / Invalid / Dup</th>
                <th>Inspect</th>
              </tr>
            </thead>
            <tbody>
              {uploads.map((u) => (
                <tr key={u.id}>
                  <td>#{u.id}</td>
                  <td>
                    <FileSpreadsheet size={14} style={{ verticalAlign: "middle", marginRight: 6 }} />
                    {u.original_filename}
                  </td>
                  <td>Asset #{u.equipment_id}</td>
                  <td>
                    {u.file_format.toUpperCase()} ({(u.file_size_bytes / 1024).toFixed(1)} KB)
                  </td>
                  <td>
                    <span
                      className={`badge ${
                        u.status === "imported"
                          ? "badge-success"
                          : u.status === "imported_with_warnings"
                          ? "badge-warning"
                          : u.status === "failed"
                          ? "badge-danger"
                          : "badge-info"
                      }`}
                    >
                      {u.status}
                    </span>
                  </td>
                  <td>
                    {u.row_count_valid} / {u.row_count_invalid} / {u.row_count_duplicates}
                  </td>
                  <td>
                    <button
                      className="btn btn-secondary btn-sm"
                      onClick={() => void loadRecords(u.id, recordFilter)}
                    >
                      View Records
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {selectedUploadId && (
        <div className="card">
          <div className="flex-row" style={{ justifyContent: "space-between", marginBottom: 10 }}>
            <h2 className="card-title" style={{ margin: 0 }}>
              Processed Records — Upload #{selectedUploadId}
            </h2>
            <select
              className="select"
              style={{ width: 190 }}
              value={recordFilter}
              onChange={(e) => {
                const next = e.target.value as "all" | "valid" | "invalid";
                setRecordFilter(next);
                void loadRecords(selectedUploadId, next);
              }}
            >
              <option value="all">All Readings</option>
              <option value="valid">Valid Only</option>
              <option value="invalid">Flagged / Invalid Only</option>
            </select>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Row</th>
                  <th>Timestamp</th>
                  <th>Sensor</th>
                  <th>Type / Unit</th>
                  <th>Raw Value</th>
                  <th>Numeric Value</th>
                  <th>Status / Issue</th>
                </tr>
              </thead>
              <tbody>
                {records.map((r) => (
                  <tr key={r.id}>
                    <td>{r.row_index}</td>
                    <td>{r.timestamp ? new Date(r.timestamp).toISOString() : r.raw_timestamp || "Missing"}</td>
                    <td>{r.sensor_name}</td>
                    <td>
                      {r.sensor_type} ({r.unit})
                    </td>
                    <td>{r.raw_value ?? "—"}</td>
                    <td>{r.numeric_value ?? "—"}</td>
                    <td>
                      {r.is_valid ? (
                        <span className="badge badge-success">valid</span>
                      ) : (
                        <span className="badge badge-danger">{r.validation_issue}</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
