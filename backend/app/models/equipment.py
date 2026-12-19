from datetime import date, datetime, timezone
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Equipment(Base):
    """HVAC Equipment and Asset registry (AHU, chiller, cooling tower, pump, fan, motor)."""

    __tablename__ = "equipment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    asset_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    category: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True
    )  # AHU, chiller, cooling tower, pump, fan, motor
    manufacturer: Mapped[str] = mapped_column(String(120), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    serial_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    location: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    installation_date: Mapped[date] = mapped_column(Date, nullable=False)
    operating_status: Mapped[str] = mapped_column(
        String(40), default="operational", nullable=False, index=True
    )  # operational, standby, maintenance, fault, archived
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    specifications: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    components: Mapped[list["EquipmentComponent"]] = relationship(
        "EquipmentComponent", back_populates="equipment", cascade="all, delete-orphan"
    )
    maintenance_records: Mapped[list["MaintenanceRecord"]] = relationship(
        "MaintenanceRecord", back_populates="equipment", cascade="all, delete-orphan"
    )
    sensor_uploads: Mapped[list["SensorUpload"]] = relationship(
        "SensorUpload", back_populates="equipment"
    )


class EquipmentComponent(Base):
    """Sub-components inside an HVAC asset (filter, coil, damper, fan, valve, sensor)."""

    __tablename__ = "equipment_components"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    component_type: Mapped[str] = mapped_column(
        String(40), nullable=False, index=True
    )  # filter, coil, damper, fan, valve, sensor
    manufacturer: Mapped[str | None] = mapped_column(String(120), nullable=True)
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), default="healthy", nullable=False
    )  # healthy, warning, critical, replaced
    installed_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_inspected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    equipment: Mapped["Equipment"] = relationship("Equipment", back_populates="components")


class MaintenanceRecord(Base):
    """Maintenance history and inspection logs linked to equipment and optional components."""

    __tablename__ = "maintenance_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    component_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("equipment_components.id", ondelete="SET NULL"), nullable=True
    )
    performed_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    maintenance_type: Mapped[str] = mapped_column(
        String(40), default="preventive", nullable=False
    )  # preventive, corrective, inspection, calibration
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    performed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    next_due_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), default="completed", nullable=False
    )  # completed, scheduled, in_progress
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    equipment: Mapped["Equipment"] = relationship("Equipment", back_populates="maintenance_records")
