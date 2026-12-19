from datetime import datetime, timezone
from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class EquipmentDigitalTwin(Base):
    """
    Software Digital Twin representation of a registered HVAC asset.
    Strictly separates measured, estimated, and simulated values and tracks sync state.
    """

    __tablename__ = "equipment_digital_twins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    template_name: Mapped[str] = mapped_column(String(100), default="AHU-Standard-Twin-v1", nullable=False)
    twin_version: Mapped[str] = mapped_column(String(40), default="1.0.0", nullable=False)
    operating_parameters: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    component_states: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    component_relationships: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    measured_values: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    estimated_values: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    simulated_values: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    sync_status: Mapped[str] = mapped_column(
        String(40), default="never_synced", nullable=False
    )  # synced, stale_out_of_sync, incomplete, never_synced
    sync_warnings: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_upload_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    software_twin_disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    updated_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
