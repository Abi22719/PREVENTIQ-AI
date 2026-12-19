from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class CarbonConfigUpdate(BaseModel):
    region_name: str = Field(..., min_length=2, max_length=120)
    emission_factor_kg_co2e_per_kwh: float = Field(..., gt=0.0, le=2.5)
    source_reference: str = Field(..., min_length=3, max_length=250)
    electricity_tariff_per_kwh: float = Field(default=0.14, gt=0.01, le=2.0)


class CarbonConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    region_name: str
    emission_factor_kg_co2e_per_kwh: float
    source_reference: str
    electricity_tariff_per_kwh: float
    is_default: bool
    updated_at: datetime


class AnalyzeEnergyCarbonRequest(BaseModel):
    equipment_id: int
    upload_id: Optional[int] = None
    period_granularity: Literal["daily", "weekly", "monthly"] = "daily"
    operating_hours_per_day: float = Field(default=14.0, ge=1.0, le=24.0)
    emission_config_id: Optional[int] = None


class EnergyCarbonRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    upload_id: Optional[int] = None
    period_granularity: str
    total_energy_kwh: float
    baseline_expected_kwh: float
    estimated_wastage_kwh: float
    estimated_carbon_kg_co2e: float
    efficiency_score_pct: float
    before_maintenance_kwh: Optional[float] = None
    after_maintenance_kwh: Optional[float] = None
    potential_savings_kwh: float
    trend_series: list[dict[str, Any]]
    assumptions: list[str]
    emission_factor_used: float
    emission_factor_source: str
    is_estimated: bool
    created_at: datetime


class EquipmentEnergyComparisonItem(BaseModel):
    equipment_id: int
    asset_id: str
    equipment_name: str
    total_energy_kwh: float
    estimated_wastage_kwh: float
    estimated_carbon_kg_co2e: float
    efficiency_score_pct: float
