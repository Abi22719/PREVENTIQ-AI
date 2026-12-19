from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CausalEngineeringRule(Base):
    """Configurable engineering rule encoding HVAC component causal pathways and evidence criteria."""

    __tablename__ = "causal_engineering_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    rule_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    target_component_type: Mapped[str] = mapped_column(
        String(40), nullable=False, index=True
    )  # filter, fan, coil, damper, valve, sensor
    fault_hypothesis_title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    rule_conditions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    contradicting_conditions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    distinguishing_measurements: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    assumptions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class CausalInvestigation(Base):
    """Rule-based causal root-cause investigation generating competing hypotheses (never proven facts)."""

    __tablename__ = "causal_investigations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    detection_run_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("fault_detection_runs.id", ondelete="SET NULL"), nullable=True
    )
    investigation_case_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("fault_investigation_cases.id", ondelete="SET NULL"), nullable=True
    )
    trigger_summary: Mapped[str] = mapped_column(String(300), nullable=False)
    rules_evaluated_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    assumptions_applied: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    non_causal_notice: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    hypotheses: Mapped[list["CausalHypothesis"]] = relationship(
        "CausalHypothesis", back_populates="investigation", cascade="all, delete-orphan"
    )


class CausalHypothesis(Base):
    """Individual competing root-cause hypothesis with supporting/contradicting evidence and technician review."""

    __tablename__ = "causal_hypotheses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    causal_investigation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("causal_investigations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rule_code: Mapped[str] = mapped_column(String(60), nullable=False)
    component_type: Mapped[str] = mapped_column(String(40), nullable=False)
    hypothesis_title: Mapped[str] = mapped_column(String(200), nullable=False)
    plausibility_score: Mapped[float] = mapped_column(Float, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    causal_pathway: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    supporting_evidence: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    contradicting_evidence: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    distinguishing_measurements: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    assumptions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    technician_status: Mapped[str] = mapped_column(
        String(30), default="proposed", nullable=False
    )  # proposed, confirmed, rejected
    technician_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    investigation: Mapped["CausalInvestigation"] = relationship(
        "CausalInvestigation", back_populates="hypotheses"
    )
