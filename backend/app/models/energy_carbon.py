from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CarbonEmissionConfig(Base):
    """Configurable electricity grid carbon emission factors and tariff assumptions."""

    __tablename__ = "carbon_emission_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    region_name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    emission_factor_kg_co2e_per_kwh: Mapped[float] = mapped_column(Float, default=0.417, nullable=False)
    source_reference: Mapped[str] = mapped_column(String(250), nullable=False)
    electricity_tariff_per_kwh: Mapped[float] = mapped_column(Float, default=0.14, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class EnergyCarbonRecord(Base):
    """Equipment energy consumption, wastage, and estimated carbon emissions record."""

    __tablename__ = "energy_carbon_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    upload_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("sensor_uploads.id", ondelete="SET NULL"), nullable=True
    )
    period_granularity: Mapped[str] = mapped_column(
        String(20), default="daily", nullable=False
    )  # daily, weekly, monthly
    total_energy_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    baseline_expected_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_wastage_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_carbon_kg_co2e: Mapped[float] = mapped_column(Float, nullable=False)
    efficiency_score_pct: Mapped[float] = mapped_column(Float, nullable=False)
    before_maintenance_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    after_maintenance_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    potential_savings_kwh: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    trend_series: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    assumptions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    emission_factor_used: Mapped[float] = mapped_column(Float, nullable=False)
    emission_factor_source: Mapped[str] = mapped_column(String(250), nullable=False)
    is_estimated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
