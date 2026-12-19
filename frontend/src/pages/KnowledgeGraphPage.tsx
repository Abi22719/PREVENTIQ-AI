import { FormEvent, useEffect, useState } from "react";
import { Network, Plus } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type {
  KnowledgeGraphVersion,
  PropagationAnalysis,
} from "../types";

const TYPE_COLORS: Record<string, string> = {
  asset: "#0f172a",
  component: "#0284c7",
  sensor: "#059669",
  fault: "#dc2626",
  maintenance_action: "#7c3aed",
};

const TYPE_Y: Record<string, number> = {
  fault: 50,
  asset: 125,
  component: 205,
  sensor: 295,
  maintenance_action: 375,
};

export function KnowledgeGraphPage() {
  const { hasRole } = useAuth();
  const canEdit = hasRole("Admin", "Facility Manager");

  const [graphs, setGraphs] = useState<KnowledgeGraphVersion[]>([]);
  const [activeGraph, setActiveGraph] = useState<KnowledgeGraphVersion | null>(null);
  const [sourceNode, setSourceNode] = useState("fault:filter_restriction");
  const [propagation, setPropagation] = useState<PropagationAnalysis | null>(null);

  // Add edge state
  const [edgeSrc, setEdgeSrc] = useState("comp:filter");
  const [edgeTgt, setEdgeTgt] = useState("comp:coil");
  const [edgeRel, setEdgeRel] = useState("propagates_to");
  const [edgeStatus, setEdgeStatus] = useState<"verified_engineering" | "hypothetical">("hypothetical");
  const [edgeRef, setEdgeRef] = useState("Site Engineering Review");

  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadGraphs = async () => {
    try {
      const data = await apiRequest<KnowledgeGraphVersion[]>("/knowledge-graph");
      setGraphs(data);
      if (data.length > 0) {
        setActiveGraph(data[0]);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load knowledge graphs.");
    }
  };

  useEffect(() => {
    void loadGraphs();
  }, []);

  const handleAnalyzePropagation = async () => {
    if (!activeGraph) return;
    setError("");
    try {
      const res = await apiRequest<PropagationAnalysis>(
        `/knowledge-graph/${activeGraph.id}/propagation?source_node_key=${encodeURIComponent(sourceNode)}`
      );
      setPropagation(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Propagation analysis failed.");
    }
  };

  const handleAddEdge = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeGraph) return;
    setError("");
    setNotice("");
    try {
      await apiRequest(`/knowledge-graph/${activeGraph.id}/edges`, {
        method: "POST",
        body: JSON.stringify({
          source_node_key: edgeSrc,
          target_node_key: edgeTgt,
          relationship_type: edgeRel,
          verification_status: edgeStatus,
          source_reference: edgeRef,
          confidence_weight: edgeStatus === "verified_engineering" ? 0.9 : 0.6,
        }),
      });
      setNotice(`Added ${edgeStatus} relationship ${edgeSrc} -> ${edgeTgt}.`);
      const refreshed = await apiRequest<KnowledgeGraphVersion>(`/knowledge-graph/${activeGraph.id}`);
      setActiveGraph(refreshed);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add edge.");
    }
  };

  // Compute simple deterministic layered SVG positions
  const nodePositions: Record<string, { x: number; y: number }> = {};
  if (activeGraph) {
    const groups: Record<string, typeof activeGraph.nodes> = {};
    for (const n of activeGraph.nodes) {
      groups[n.node_type] = groups[n.node_type] || [];
      groups[n.node_type].push(n);
    }
    for (const [ntype, list] of Object.entries(groups)) {
      const y = TYPE_Y[ntype] ?? 200;
      const step = 920 / (list.length + 1);
      list.forEach((n, idx) => {
        nodePositions[n.node_key] = { x: 40 + step * (idx + 1), y };
      });
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Failure Propagation &amp; Knowledge Graph</h1>
          <p className="page-subtitle">
            Explore NetworkX HVAC dependency &amp; fault propagation paths — distinguishing verified engineering links from hypothetical relationships.
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      {activeGraph && (
        <>
          <div className="card">
            <div className="flex-row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
              <div>
                <strong>{activeGraph.name}</strong>{" "}
                {graphs.length > 1 ? (
                  <select
                    className="select"
                    style={{ width: 160, display: "inline-block", marginLeft: 6 }}
                    value={activeGraph.id}
                    onChange={(e) => {
                      const found = graphs.find((g) => g.id === Number(e.target.value));
                      if (found) setActiveGraph(found);
                    }}
                  >
                    {graphs.map((g) => (
                      <option key={g.id} value={g.id}>
                        {g.version_tag}
                      </option>
                    ))}
                  </select>
                ) : (
                  <span className="badge badge-info">{activeGraph.version_tag}</span>
                )}
                <div style={{ fontSize: "0.8rem", color: "#64748b" }}>
                  Source: {activeGraph.source_info} • {activeGraph.nodes.length} nodes •{" "}
                  {activeGraph.edges.length} edges
                </div>
              </div>
              <div className="flex-row">
                <select
                  className="select"
                  style={{ width: 230 }}
                  value={sourceNode}
                  onChange={(e) => setSourceNode(e.target.value)}
                >
                  {activeGraph.nodes.map((n) => (
                    <option key={n.node_key} value={n.node_key}>
                      [{n.node_type}] {n.label}
                    </option>
                  ))}
                </select>
                <button className="btn btn-primary" onClick={handleAnalyzePropagation}>
                  <Network size={16} /> Trace Propagation
                </button>
              </div>
            </div>

            <div style={{ overflowX: "auto", border: "1px solid #e2e8f0", borderRadius: 8, background: "#f8fafc" }}>
              <svg width="1000" height="430" viewBox="0 0 1000 430">
                <defs>
                  <marker id="arrow" markerWidth="8" markerHeight="6" refX="8" refY="3" orient="auto">
                    <polygon points="0 0, 8 3, 0 6" fill="#64748b" />
                  </marker>
                </defs>
                {activeGraph.edges.map((e) => {
                  const s = nodePositions[e.source_node_key];
                  const t = nodePositions[e.target_node_key];
                  if (!s || !t) return null;
                  const isHyp = e.verification_status === "hypothetical";
                  return (
                    <line
                      key={e.id}
                      x1={s.x}
                      y1={s.y}
                      x2={t.x}
                      y2={t.y}
                      stroke={isHyp ? "#d97706" : "#64748b"}
                      strokeWidth={isHyp ? 1.8 : 1.4}
                      strokeDasharray={isHyp ? "5 4" : undefined}
                      strokeOpacity={0.65}
                      markerEnd="url(#arrow)"
                    />
                  );
                })}
                {activeGraph.nodes.map((n) => {
                  const pos = nodePositions[n.node_key];
                  if (!pos) return null;
                  const fill = TYPE_COLORS[n.node_type] || "#334155";
                  const selected = n.node_key === sourceNode;
                  return (
                    <g
                      key={n.id}
                      style={{ cursor: "pointer" }}
                      onClick={() => setSourceNode(n.node_key)}
                    >
                      <circle
                        cx={pos.x}
                        cy={pos.y}
                        r={selected ? 16 : 12}
                        fill={fill}
                        stroke={selected ? "#facc15" : "#ffffff"}
                        strokeWidth={selected ? 3 : 2}
                      />
                      <text
                        x={pos.x}
                        y={pos.y + 24}
                        textAnchor="middle"
                        fontSize="10"
                        fill="#0f172a"
                        fontWeight={selected ? "700" : "500"}
                      >
                        {n.label.length > 22 ? n.label.slice(0, 20) + "…" : n.label}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </div>
            <div style={{ fontSize: "0.78rem", color: "#64748b", marginTop: 8 }}>
              Legend: Solid edges = <strong>verified_engineering</strong> • Dashed amber edges ={" "}
              <strong>hypothetical</strong> • Click any node to select as propagation source.
            </div>
          </div>

          {propagation && (
            <div className="card">
              <h2 className="card-title">
                Downstream Propagation Paths from <code>{propagation.source_node_key}</code> (
                {propagation.reachable_nodes_count} reachable nodes)
              </h2>
              <div className="alert alert-warning">{propagation.physics_validity_note}</div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Propagation Path</th>
                      <th>Status</th>
                      <th>Path Weight</th>
                      <th>Downstream Impact</th>
                    </tr>
                  </thead>
                  <tbody>
                    {propagation.paths.map((p, idx) => (
                      <tr key={idx}>
                        <td style={{ fontSize: "0.83rem" }}>{p.path_labels.join(" → ")}</td>
                        <td>
                          {p.contains_hypothetical_edge ? (
                            <span className="badge badge-warning">Includes Hypothetical</span>
                          ) : (
                            <span className="badge badge-success">Verified Engineering</span>
                          )}
                        </td>
                        <td>{p.path_confidence}</td>
                        <td style={{ fontSize: "0.83rem" }}>{p.downstream_impacts.join(", ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {canEdit && (
            <div className="card">
              <h2 className="card-title">Add Component Relationship (Admin / Facility Manager)</h2>
              <form onSubmit={handleAddEdge} className="grid grid-3" style={{ alignItems: "end" }}>
                <div className="form-group">
                  <label className="form-label">Source Node</label>
                  <select className="select" value={edgeSrc} onChange={(e) => setEdgeSrc(e.target.value)}>
                    {activeGraph.nodes.map((n) => (
                      <option key={n.node_key} value={n.node_key}>
                        {n.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="form-group">
                  <label className="form-label">Target Node</label>
                  <select className="select" value={edgeTgt} onChange={(e) => setEdgeTgt(e.target.value)}>
                    {activeGraph.nodes.map((n) => (
                      <option key={n.node_key} value={n.node_key}>
                        {n.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="form-group">
                  <label className="form-label">Relationship Type</label>
                  <input className="input" value={edgeRel} onChange={(e) => setEdgeRel(e.target.value)} />
                </div>
                <div className="form-group">
                  <label className="form-label">Verification Status</label>
                  <select
                    className="select"
                    value={edgeStatus}
                    onChange={(e) =>
                      setEdgeStatus(e.target.value as "verified_engineering" | "hypothetical")
                    }
                  >
                    <option value="verified_engineering">verified_engineering</option>
                    <option value="hypothetical">hypothetical</option>
                  </select>
                </div>
                <div className="form-group">
                  <label className="form-label">Source Reference</label>
                  <input className="input" value={edgeRef} onChange={(e) => setEdgeRef(e.target.value)} required />
                </div>
                <div className="form-group">
                  <button type="submit" className="btn btn-primary">
                    <Plus size={15} /> Add Relationship
                  </button>
                </div>
              </form>
            </div>
          )}
        </>
      )}
    </div>
  );
}
