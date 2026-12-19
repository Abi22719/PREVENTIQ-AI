from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class BayesianNetworkConfig(Base):
    """Transparent, configurable Bayesian fault diagnosis network (priors + likelihood CPTs)."""

    __tablename__ = "bayesian_network_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(40), default="1.0.0", nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    fault_categories: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    priors: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    likelihood_tables: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    prior_source_note: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class BayesianDiagnosisSession(Base):
    """Multi-hypothesis Bayesian diagnosis investigation tracking sequential evidence updates."""

    __tablename__ = "bayesian_diagnosis_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    network_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("bayesian_network_configs.id"), nullable=False
    )
    detection_run_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("fault_detection_runs.id", ondelete="SET NULL"), nullable=True
    )
    causal_investigation_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("causal_investigations.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    current_posteriors: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    evidence_summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    conflicting_evidence_notes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    missing_evidence_notes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    calibration_disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    updates: Mapped[list["BayesianEvidenceUpdate"]] = relationship(
        "BayesianEvidenceUpdate", back_populates="session", cascade="all, delete-orphan"
    )


class BayesianEvidenceUpdate(Base):
    """Audit record for each Bayesian belief update step showing prior->posterior shifts and reasons."""

    __tablename__ = "bayesian_evidence_updates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    session_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("bayesian_diagnosis_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    step_number: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence_source: Mapped[str] = mapped_column(String(60), nullable=False)
    evidence_items: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    prior_snapshot: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    posterior_snapshot: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    hypothesis_explanations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    recorded_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    session: Mapped["BayesianDiagnosisSession"] = relationship("BayesianDiagnosisSession", back_populates="updates")
