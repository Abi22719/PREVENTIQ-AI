import { useEffect, useState } from "react";
import { BookOpen, Bot, MessageSquarePlus, Send, Trash2 } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useToast } from "../context/ToastContext";
import {
  AiChatMessage,
  EmptyState,
  ErrorState,
  FilterDropdown,
  Modal,
  StatusBadge,
} from "../components/ui";
import type { CopilotConversation, Equipment, TechnicalDocument } from "../types";

const SUGGESTED_QUESTIONS = [
  "Why was this equipment flagged?",
  "Which sensor supports this diagnosis?",
  "What should I inspect?",
  "Show previous maintenance records.",
];

export function CopilotPage() {
  const { pushToast } = useToast();
  const [equipment, setEquipment] = useState<Equipment[]>([]);
  const [docs, setDocs] = useState<TechnicalDocument[]>([]);
  const [conversations, setConversations] = useState<CopilotConversation[]>([]);
  const [activeConv, setActiveConv] = useState<CopilotConversation | null>(null);
  const [selectedDoc, setSelectedDoc] = useState<TechnicalDocument | null>(null);
  const [equipmentId, setEquipmentId] = useState<number>(0);
  const [question, setQuestion] = useState("");
  const [observationByMsg, setObservationByMsg] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const loadAll = async () => {
    try {
      const [eqRes, docRes, convRes] = await Promise.all([
        apiRequest<{ items: Equipment[] }>("/equipment?page=1&page_size=50"),
        apiRequest<TechnicalDocument[]>("/copilot/docs"),
        apiRequest<CopilotConversation[]>("/copilot/conversations"),
      ]);
      const items = eqRes.items || [];
      setEquipment(items);
      setDocs(docRes);
      setConversations(convRes);
      if (items.length > 0 && equipmentId === 0) setEquipmentId(items[0].id);
      if (convRes.length > 0 && !activeConv) setActiveConv(convRes[0]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to initialize Technician AI Copilot.");
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  const handleAsk = async (promptText?: string) => {
    const q = (promptText ?? question).trim();
    if (!q) return;
    setBusy(true);
    setError("");
    try {
      const conv = await apiRequest<CopilotConversation>("/copilot/ask", {
        method: "POST",
        body: JSON.stringify({
          equipment_id: equipmentId || null,
          conversation_id: activeConv?.equipment_id === equipmentId ? activeConv?.id : null,
          question: q,
        }),
      });
      setActiveConv(conv);
      setConversations((prev) => [conv, ...prev.filter((c) => c.id !== conv.id)]);
      if (!promptText) setQuestion("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Copilot query failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleFeedback = async (messageId: number, feedback: "helpful" | "incomplete" | "inaccurate") => {
    setError("");
    try {
      await apiRequest(`/copilot/messages/${messageId}/feedback`, {
        method: "POST",
        body: JSON.stringify({
          technician_feedback: feedback,
          technician_observation: observationByMsg[messageId] || null,
        }),
      });
      pushToast("Feedback Saved", "success", "Technician observation logged to audit trail.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to record feedback.");
    }
  };

  const activeEq = equipment.find((e) => e.id === equipmentId);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Technician AI Copilot</h1>
          <p className="page-subtitle">
            Evidence-grounded troubleshooting assistant anchored strictly to live equipment telemetry, repair history, and approved HVAC SOPs.
          </p>
        </div>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={() => setActiveConv(null)}
        >
          <Trash2 size={14} /> Clear / New Conversation
        </button>
      </div>

      {error && <ErrorState message={error} />}

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(220px, 260px) minmax(0, 1fr) minmax(240px, 290px)",
          gap: 16,
          alignItems: "start",
        }}
        className="copilot-grid"
      >
        {/* Left Panel: Equipment Selector & Conversation History */}
        <div style={{ display: "grid", gap: 14 }}>
          <div className="card" style={{ marginBottom: 0 }}>
            <FilterDropdown
              label="Target Equipment"
              value={equipmentId}
              onChange={(v) => {
                setEquipmentId(Number(v));
                setActiveConv(null);
              }}
              options={[
                { value: 0, label: "No specific asset (SOP only)" },
                ...equipment.map((eq) => ({ value: eq.id, label: `${eq.asset_id} — ${eq.name}` })),
              ]}
            />
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              style={{ width: "100%", marginTop: 10 }}
              onClick={() => setActiveConv(null)}
            >
              <MessageSquarePlus size={14} /> Start Fresh Thread
            </button>
          </div>

          <div className="card" style={{ marginBottom: 0 }}>
            <h3 className="card-title" style={{ fontSize: "0.9rem" }}>Recent Conversations ({conversations.length})</h3>
            {conversations.length === 0 ? (
              <p style={{ fontSize: "0.8rem", color: "var(--text-secondary)", margin: 0 }}>No prior threads yet.</p>
            ) : (
              <div style={{ display: "grid", gap: 6 }}>
                {conversations.slice(0, 8).map((c) => (
                  <button
                    key={c.id}
                    type="button"
                    className={`btn btn-sm ${activeConv?.id === c.id ? "btn-primary" : "btn-secondary"}`}
                    style={{ justifyContent: "flex-start", textAlign: "left", whiteSpace: "normal", height: "auto", padding: "7px 10px" }}
                    onClick={() => setActiveConv(c)}
                  >
                    {c.title}
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Main Panel: AI Conversation */}
        <div className="card" style={{ marginBottom: 0, display: "flex", flexDirection: "column", gap: 14 }}>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {SUGGESTED_QUESTIONS.map((q) => (
              <button key={q} type="button" className="btn btn-secondary btn-sm" onClick={() => void handleAsk(q)}>
                {q}
              </button>
            ))}
          </div>

          <div style={{ minHeight: 340, maxHeight: 540, overflowY: "auto", padding: "6px 2px" }}>
            {!activeConv ? (
              <EmptyState
                title="Ask PreventIQ Technician Copilot"
                description="Select an equipment asset or click any suggested question above to retrieve real telemetry, historical repairs, and approved SOP steps."
                icon={<Bot size={20} />}
              />
            ) : (
              activeConv.messages.map((m) => (
                <AiChatMessage
                  key={m.id}
                  message={m}
                  observationValue={observationByMsg[m.id]}
                  onObservationChange={(val) => setObservationByMsg((prev) => ({ ...prev, [m.id]: val }))}
                  onFeedback={(fb) => void handleFeedback(m.id, fb)}
                />
              ))
            )}
          </div>

          <div style={{ display: "flex", gap: 8, borderTop: "1px solid var(--border)", paddingTop: 12 }}>
            <input
              type="text"
              className="input"
              placeholder="Ask why the equipment was flagged, which sensor supports it, or what to inspect..."
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") void handleAsk();
              }}
            />
            <button type="button" className="btn btn-primary" disabled={busy || !question.trim()} onClick={() => void handleAsk()}>
              <Send size={15} />
              {busy ? "Thinking..." : "Send"}
            </button>
          </div>
        </div>

        {/* Right Panel: Equipment Context & Approved Technical Docs */}
        <div style={{ display: "grid", gap: 14 }}>
          <div className="card" style={{ marginBottom: 0 }}>
            <h3 className="card-title" style={{ fontSize: "0.9rem" }}>Equipment Context</h3>
            {!activeEq ? (
              <p style={{ fontSize: "0.8rem", color: "var(--text-secondary)", margin: 0 }}>
                Select an equipment asset on the left to inspect context.
              </p>
            ) : (
              <div style={{ display: "grid", gap: 6, fontSize: "0.8rem" }}>
                <div><strong className="mono">{activeEq.asset_id}</strong> — {activeEq.name}</div>
                <div style={{ color: "var(--text-secondary)" }}>{activeEq.category} · {activeEq.location}</div>
                <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                  <StatusBadge status={activeEq.operating_status} />
                  <span style={{ color: "var(--text-secondary)" }}>Components: {activeEq.component_count}</span>
                </div>
              </div>
            )}
          </div>

          <div className="card" style={{ marginBottom: 0 }}>
            <h3 className="card-title" style={{ fontSize: "0.9rem" }}>
              <BookOpen size={15} /> Approved SOP Documents ({docs.length})
            </h3>
            <div style={{ display: "grid", gap: 8 }}>
              {docs.map((d) => (
                <button
                  key={d.id}
                  type="button"
                  onClick={() => setSelectedDoc(d)}
                  style={{
                    textAlign: "left",
                    background: "var(--bg-subtle)",
                    border: "1px solid var(--border)",
                    borderRadius: 8,
                    padding: "9px 11px",
                    cursor: "pointer",
                    color: "var(--text-primary)",
                  }}
                >
                  <div className="mono" style={{ fontSize: "0.73rem", color: "var(--accent)", fontWeight: 600 }}>{d.doc_code}</div>
                  <div style={{ fontSize: "0.8rem", fontWeight: 600, marginTop: 2 }}>{d.title}</div>
                  <div style={{ fontSize: "0.73rem", color: "var(--text-secondary)", marginTop: 2 }}>{d.section_title}</div>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      <Modal
        open={Boolean(selectedDoc)}
        title={selectedDoc ? `${selectedDoc.doc_code}: ${selectedDoc.title}` : ""}
        onClose={() => setSelectedDoc(null)}
      >
        {selectedDoc && (
          <div style={{ display: "grid", gap: 12, fontSize: "0.86rem" }}>
            <div style={{ fontWeight: 600, color: "var(--accent)" }}>{selectedDoc.section_title}</div>
            <p style={{ margin: 0, color: "var(--text-primary)" }}>{selectedDoc.content}</p>
            <div>
              <strong>Approved Inspection Steps:</strong>
              <ol style={{ margin: "6px 0 0", paddingLeft: 20 }}>
                {selectedDoc.inspection_steps.map((st, idx) => (
                  <li key={idx} style={{ marginBottom: 4 }}>{st}</li>
                ))}
              </ol>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
