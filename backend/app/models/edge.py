from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class EdgeGateway(Base):
    """Local edge gateway status tracking connectivity, buffering, and cloud sync health."""

    __tablename__ = "edge_gateways"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    gateway_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    equipment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="SET NULL"), nullable=True, index=True
    )
    connectivity_status: Mapped[str] = mapped_column(
        String(30), default="online", nullable=False
    )  # online, offline, degraded
    internet_connected: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_successful_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    local_equipment_status: Mapped[str] = mapped_column(String(40), default="nominal_local", nullable=False)
    sync_error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class OfflineSensorBuffer(Base):
    """Local sensor buffer storing readings & lightweight local alerts during connectivity loss."""

    __tablename__ = "offline_sensor_buffer"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    gateway_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("edge_gateways.id", ondelete="CASCADE"), nullable=False, index=True
    )
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    client_record_uuid: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    sensor_name: Mapped[str] = mapped_column(String(120), nullable=False)
    sensor_type: Mapped[str] = mapped_column(String(60), nullable=False)
    unit: Mapped[str] = mapped_column(String(40), default="unit", nullable=False)
    numeric_value: Mapped[float] = mapped_column(Float, nullable=False)
    local_anomaly_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    local_alert_message: Mapped[str | None] = mapped_column(String(250), nullable=True)
    sync_status: Mapped[str] = mapped_column(
        String(30), default="buffered", nullable=False, index=True
    )  # buffered, synced, duplicate_skipped, conflict_resolved, failed
    conflict_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EdgeSyncLog(Base):
    """Audit record for edge-to-cloud synchronization batches and conflict resolution."""

    __tablename__ = "edge_sync_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    gateway_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("edge_gateways.id", ondelete="CASCADE"), nullable=False, index=True
    )
    records_attempted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_synced: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicates_skipped: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    conflicts_detected: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="success", nullable=False)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
