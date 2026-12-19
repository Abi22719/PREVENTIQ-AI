import { useEffect, useState } from "react";
import { Activity, CloudOff, Database, RefreshCw, UploadCloud, Wifi } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useToast } from "../context/ToastContext";
import {
  DataTable,
  ErrorState,
  FilterDropdown,
  KpiCard,
  StatusBadge,
  type DataTableColumn,
} from "../components/ui";
import type { EdgeGateway, EdgeSyncLog, Equipment, OfflineSensorBuffer } from "../types";

export function EdgeOfflinePage() {
  const { pushToast } = useToast();
  const [gateways, setGateways] = useState<EdgeGateway[]>([]);
  const [equipment, setEquipment] = useState<Equipment[]>([]);
  const [buffers, setBuffers] = useState<OfflineSensorBuffer[]>([]);
  const [logs, setLogs] = useState<EdgeSyncLog[]>([]);
  const [selectedGatewayId, setSelectedGatewayId] = useState<number>(0);
  const [selectedEquipmentId, setSelectedEquipmentId] = useState<number>(0);
  const [sensorName, setSensorName] = useState("supply_air_temp");
  const [sensorType, setSensorType] = useState("temperature");
  const [sensorValue, setSensorValue] = useState<number>(21.5);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const loadAll = async () => {
    try {
      const [gwRes, eqRes, bufRes, logRes] = await Promise.all([
        apiRequest<EdgeGateway[]>("/edge/gateways"),
        apiRequest<{ items: Equipment[] }>("/equipment?page=1&page_size=50"),
        apiRequest<OfflineSensorBuffer[]>("/edge/buffer"),
        apiRequest<EdgeSyncLog[]>("/edge/sync-logs"),
      ]);
      setGateways(gwRes);
      const eqItems = eqRes.items || [];
      setEquipment(eqItems);
      setBuffers(bufRes);
      setLogs(logRes);
      if (gwRes.length > 0 && selectedGatewayId === 0) setSelectedGatewayId(gwRes[0].id);
      if (eqItems.length > 0 && selectedEquipmentId === 0) setSelectedEquipmentId(eqItems[0].id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load edge gateway telemetry.");
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  const activeGateway = gateways.find((g) => g.id === selectedGatewayId) || gateways[0] || null;

  const handleToggleConnectivity = async (goOnline: boolean) => {
    if (!activeGateway) return;
    setError("");
    try {
      await apiRequest(`/edge/gateways/${activeGateway.id}/connectivity`, {
        method: "PUT",
        body: JSON.stringify({
          connectivity_status: goOnline ? "online" : "offline",
          internet_connected: goOnline,
          sync_error_message: goOnline ? null : "WAN outage simulated: buffering readings locally.",
        }),
      });
      pushToast(
        goOnline ? "Gateway Online" : "Gateway Offline",
        goOnline ? "success" : "warning",
        `${activeGateway.gateway_code} switched to ${goOnline ? "ONLINE" : "OFFLINE"}.`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update gateway connectivity.");
    }
  };

  const handleBufferReading = async () => {
    if (!activeGateway || !selectedEquipmentId) return;
    setBusy(true);
    setError("");
    try {
      const rec = await apiRequest<OfflineSensorBuffer>("/edge/buffer", {
        method: "POST",
        body: JSON.stringify({
          gateway_id: activeGateway.id,
          equipment_id: selectedEquipmentId,
          sensor_name: sensorName,
          sensor_type: sensorType,
          unit: sensorType === "temperature" ? "C" : "unit",
          numeric_value: sensorValue,
        }),
      });
      pushToast(
        rec.local_anomaly_flag ? "Local Edge Alert" : "Reading Buffered",
        rec.local_anomaly_flag ? "warning" : "success",
        rec.local_alert_message || "Stored in local edge queue."
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to buffer reading.");
    } finally {
      setBusy(false);
    }
  };

  const handleSync = async () => {
    if (!activeGateway) return;
    setBusy(true);
    setError("");
    try {
      const res = await apiRequest<EdgeSyncLog>(`/edge/gateways/${activeGateway.id}/sync`, { method: "POST" });
      pushToast(
        "Cloud Sync Complete",
        "success",
        `${res.records_synced} synced, ${res.duplicates_skipped} duplicates skipped, ${res.conflicts_detected} conflicts.`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Synchronization failed.");
      await loadAll();
    } finally {
      setBusy(false);
    }
  };

  const bufferCols: DataTableColumn<OfflineSensorBuffer>[] = [
    { key: "sensor", header: "Sensor", render: (b) => <strong>{b.sensor_name} ({b.sensor_type})</strong> },
    { key: "val", header: "Value", render: (b) => <span className="tnum mono">{b.numeric_value} {b.unit}</span> },
    {
      key: "anom",
      header: "Local Anomaly Check",
      render: (b) =>
        b.local_anomaly_flag ? (
          <StatusBadge status="warning" label={b.local_alert_message || "Local Threshold Exceeded"} />
        ) : (
          <StatusBadge status="normal" label="Nominal Local" />
        ),
    },
    { key: "sync", header: "Sync Status", render: (b) => <StatusBadge status={b.sync_status} /> },
  ];

  const logCols: DataTableColumn<EdgeSyncLog>[] = [
    { key: "status", header: "Sync Status", render: (l) => <StatusBadge status={l.status} /> },
    { key: "synced", header: "Synced", render: (l) => <span className="tnum">{l.records_synced}</span> },
    { key: "dups", header: "Duplicates Skipped", render: (l) => <span className="tnum">{l.duplicates_skipped}</span> },
    { key: "conf", header: "Conflicts", render: (l) => <span className="tnum">{l.conflicts_detected}</span> },
    { key: "time", header: "Synced At", render: (l) => <span className="mono" style={{ fontSize: "0.75rem" }}>{new Date(l.synced_at).toLocaleString()}</span> },
  ];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Edge &amp; Offline Monitoring</h1>
          <p className="page-subtitle">
            Monitors field gateway connectivity, buffers sensor telemetry during WAN outages, runs lightweight local threshold checks, and syncs safely without duplicates.
          </p>
        </div>
      </div>

      {error && <ErrorState message={error} />}

      <div className="alert alert-info">
        <strong>Capability Boundary:</strong> Local offline mode performs threshold alerting and durable buffering. Advanced cloud ML, SHAP, and Copilot investigations resume once cloud connectivity is restored.
      </div>

      {activeGateway && (
        <>
          <div className="grid-4" style={{ marginBottom: 18 }}>
            <KpiCard
              label="Gateway Connectivity"
              value={activeGateway.connectivity_status.toUpperCase()}
              icon={activeGateway.internet_connected ? <Wifi size={16} /> : <CloudOff size={16} />}
              accentColor={activeGateway.internet_connected ? "#16A34A" : "#DC2626"}
              trend={activeGateway.internet_connected ? "Cloud Connected" : "Offline Buffer Mode"}
              trendTone={activeGateway.internet_connected ? "success" : "danger"}
              subtext={activeGateway.gateway_code}
            />
            <KpiCard
              label="Pending Sync Records"
              value={activeGateway.pending_sync_count}
              icon={<Database size={16} />}
              subtext={`Total buffered history: ${activeGateway.buffered_count}`}
            />
            <KpiCard
              label="Local Anomaly Status"
              value={activeGateway.local_alerts_count}
              icon={<Activity size={16} />}
              accentColor={activeGateway.local_alerts_count > 0 ? "#D97706" : "#16A34A"}
              subtext={`Local state: ${activeGateway.local_equipment_status}`}
            />
            <KpiCard
              label="Last Synchronization"
              value={activeGateway.last_successful_sync_at ? new Date(activeGateway.last_successful_sync_at).toLocaleTimeString() : "Never"}
              icon={<RefreshCw size={16} />}
              subtext={activeGateway.sync_error_message || "No sync errors"}
            />
          </div>

          <div className="grid-2" style={{ marginBottom: 18 }}>
            <div className="card" style={{ marginBottom: 0 }}>
              <h3 className="card-title">Gateway Connectivity &amp; Cloud Sync Controls</h3>
              <div className="flex-row">
                <button type="button" className="btn btn-secondary" onClick={() => void handleToggleConnectivity(false)}>
                  <CloudOff size={15} /> Simulate Offline Outage
                </button>
                <button type="button" className="btn btn-secondary" onClick={() => void handleToggleConnectivity(true)}>
                  <Wifi size={15} /> Restore Online Link
                </button>
                <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void handleSync()}>
                  <RefreshCw size={15} /> Sync Pending Buffer
                </button>
              </div>
            </div>

            <div className="card" style={{ marginBottom: 0 }}>
              <h3 className="card-title">Local Edge Buffer Ingestion</h3>
              <div className="grid-4" style={{ gap: 8, alignItems: "flex-end" }}>
                <FilterDropdown
                  label="Asset"
                  value={selectedEquipmentId}
                  onChange={(v) => setSelectedEquipmentId(Number(v))}
                  options={equipment.map((eq) => ({ value: eq.id, label: eq.asset_id }))}
                />
                <FilterDropdown
                  label="Type"
                  value={sensorType}
                  onChange={setSensorType}
                  options={[
                    { value: "temperature", label: "temperature" },
                    { value: "pressure", label: "pressure" },
                    { value: "vibration", label: "vibration" },
                    { value: "energy", label: "energy" },
                  ]}
                />
                <div>
                  <label className="form-label">Sensor Name</label>
                  <input className="input" value={sensorName} onChange={(e) => setSensorName(e.target.value)} />
                </div>
                <div>
                  <label className="form-label">Value</label>
                  <input type="number" step="0.1" className="input" value={sensorValue} onChange={(e) => setSensorValue(Number(e.target.value))} />
                </div>
              </div>
              <button type="button" className="btn btn-primary" style={{ marginTop: 12 }} disabled={busy} onClick={() => void handleBufferReading()}>
                <UploadCloud size={15} /> Buffer Reading Locally
              </button>
            </div>
          </div>
        </>
      )}

      <div className="grid-2">
        <div className="card" style={{ marginBottom: 0 }}>
          <h3 className="card-title">Buffered Sensor Readings</h3>
          <DataTable rows={buffers} columns={bufferCols} rowKey={(b) => b.id} pageSize={6} emptyMessage="No edge readings buffered yet." />
        </div>
        <div className="card" style={{ marginBottom: 0 }}>
          <h3 className="card-title">Synchronization History</h3>
          <DataTable rows={logs} columns={logCols} rowKey={(l) => l.id} pageSize={6} emptyMessage="No synchronization logs recorded yet." />
        </div>
      </div>
    </div>
  );
}
