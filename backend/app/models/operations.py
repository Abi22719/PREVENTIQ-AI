from datetime import date, datetime, timezone
from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TechnicianAvailability(Base):
    """Technician availability, shift, and HVAC skill profile for resource planning."""

    __tablename__ = "technician_availability"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    available_hours_per_week: Mapped[float] = mapped_column(Float, default=40.0, nullable=False)
    skills: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    current_shift: Mapped[str] = mapped_column(String(40), default="Day (08:00-16:00)", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class SparePartInventory(Base):
    """Spare parts & inventory stock tracking for HVAC maintenance work orders."""

    __tablename__ = "spare_part_inventory"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    part_number: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    component_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    quantity_on_hand: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reorder_level: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    unit_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    location: Mapped[str] = mapped_column(String(120), default="Central Maintenance Crib", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class WorkOrder(Base):
    """Maintenance work order with manager approval gate, scheduling, technician notes, and audit trail."""

    __tablename__ = "work_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    work_order_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    optimization_run_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("maintenance_optimization_runs.id", ondelete="SET NULL"), nullable=True
    )
    assigned_technician_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    approved_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    suspected_issue: Mapped[str] = mapped_column(String(200), nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(30), default="medium", nullable=False)  # low, medium, high, critical
    status: Mapped[str] = mapped_column(
        String(30), default="Open", nullable=False, index=True
    )  # Open, Assigned, In Progress, Completed, Cancelled
    manager_approval_status: Mapped[str] = mapped_column(
        String(30), default="pending_approval", nullable=False
    )  # pending_approval, approved, rejected
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    scheduled_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scheduled_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    technician_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    findings: Mapped[str | None] = mapped_column(Text, nullable=True)
    parts_allocated: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    maintenance_record_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("maintenance_records.id", ondelete="SET NULL"), nullable=True
    )
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    audit_logs: Mapped[list["WorkOrderAuditLog"]] = relationship(
        "WorkOrderAuditLog", back_populates="work_order", cascade="all, delete-orphan"
    )


class WorkOrderAuditLog(Base):
    """Immutable audit log of all work-order approvals, assignments, status transitions, and reschedules."""

    __tablename__ = "work_order_audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    work_order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("work_orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    previous_state: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    new_state: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    work_order: Mapped["WorkOrder"] = relationship("WorkOrder", back_populates="audit_logs")
