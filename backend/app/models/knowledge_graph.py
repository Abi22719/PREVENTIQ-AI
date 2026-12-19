from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class KnowledgeGraphVersion(Base):
    """Versioned HVAC Failure Propagation & Engineering Knowledge Graph."""

    __tablename__ = "knowledge_graph_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=True, index=True
    )
    version_tag: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_info: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    nodes: Mapped[list["KnowledgeGraphNode"]] = relationship(
        "KnowledgeGraphNode", back_populates="graph_version", cascade="all, delete-orphan"
    )
    edges: Mapped[list["KnowledgeGraphEdge"]] = relationship(
        "KnowledgeGraphEdge", back_populates="graph_version", cascade="all, delete-orphan"
    )


class KnowledgeGraphNode(Base):
    """Knowledge graph node (asset, component, sensor, fault, maintenance_action)."""

    __tablename__ = "knowledge_graph_nodes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    graph_version_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("knowledge_graph_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    node_key: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(180), nullable=False)
    node_type: Mapped[str] = mapped_column(
        String(40), nullable=False, index=True
    )  # asset, component, sensor, fault, maintenance_action
    properties: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    graph_version: Mapped["KnowledgeGraphVersion"] = relationship(
        "KnowledgeGraphVersion", back_populates="nodes"
    )


class KnowledgeGraphEdge(Base):
    """Directed relationship distinguishing verified engineering paths from hypothetical ones."""

    __tablename__ = "knowledge_graph_edges"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    graph_version_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("knowledge_graph_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_node_key: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    target_node_key: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    relationship_type: Mapped[str] = mapped_column(String(60), nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(40), default="verified_engineering", nullable=False
    )  # verified_engineering, hypothetical
    confidence_weight: Mapped[float] = mapped_column(Float, default=0.8, nullable=False)
    source_reference: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)

    graph_version: Mapped["KnowledgeGraphVersion"] = relationship(
        "KnowledgeGraphVersion", back_populates="edges"
    )
