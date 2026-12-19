from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.energy_carbon import CarbonEmissionConfig, EnergyCarbonRecord
from app.models.equipment import Equipment
from app.models.ingestion import SensorReading, SensorUpload
from app.models.learning import MaintenanceOutcomeFeedback
from app.models.simulator import CounterfactualScenarioRun
from app.schemas.energy_carbon import (
    AnalyzeEnergyCarbonRequest,
    CarbonConfigUpdate,
    EquipmentEnergyComparisonItem,
)


DEFAULT_EMISSION_FACTORS = [
    ("US EPA eGRID National Avg", 0.417, "US EPA eGRID 2023 Grid Average (kg CO2e/kWh)", 0.14, True),
    ("India CEA Grid Baseline", 0.708, "Central Electricity Authority (CEA) CO2 Baseline v19", 0.10, False),
    ("EU Average Grid Mix", 0.251, "EEA Greenhouse Gas Emission Intensity 2023", 0.22, False),
]


def ensure_default_carbon_configs(db: Session) -> list[CarbonEmissionConfig]:
    existing = {c.region_name: c for c in db.scalars(select(CarbonEmissionConfig)).all()}
    changed = False
    for region, ef, src, tariff, is_def in DEFAULT_EMISSION_FACTORS:
        if region not in existing:
            db.add(
                CarbonEmissionConfig(
                    region_name=region,
                    emission_factor_kg_co2e_per_kwh=ef,
                    source_reference=src,
                    electricity_tariff_per_kwh=tariff,
                    is_default=is_def,
                )
            )
            changed = True
    if changed:
        db.commit()
    return list(db.scalars(select(CarbonEmissionConfig)).all())


def upsert_carbon_config(db: Session, payload: CarbonConfigUpdate, user_id: int) -> CarbonEmissionConfig:
    ensure_default_carbon_configs(db)
    cfg = db.scalar(
        select(CarbonEmissionConfig).where(CarbonEmissionConfig.region_name == payload.region_name)
    )
    if cfg:
        cfg.emission_factor_kg_co2e_per_kwh = payload.emission_factor_kg_co2e_per_kwh
        cfg.source_reference = payload.source_reference
        cfg.electricity_tariff_per_kwh = payload.electricity_tariff_per_kwh
        cfg.updated_by = user_id
    else:
        cfg = CarbonEmissionConfig(**payload.model_dump(), is_default=False, updated_by=user_id)
        db.add(cfg)
    db.commit()
    db.refresh(cfg)
    return cfg


def analyze_energy_and_carbon(
    db: Session,
    payload: AnalyzeEnergyCarbonRequest,
    user_id: int,
) -> EnergyCarbonRecord:
    ensure_default_carbon_configs(db)
    eq = db.get(Equipment, payload.equipment_id)
    if not eq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    cfg = (
        db.get(CarbonEmissionConfig, payload.emission_config_id)
        if payload.emission_config_id
        else db.scalar(
            select(CarbonEmissionConfig).where(CarbonEmissionConfig.is_default.is_(True)).limit(1)
        )
    )
    if not cfg:
        cfg = db.scalar(select(CarbonEmissionConfig).limit(1))
    assert cfg is not None

    upload = (
        db.get(SensorUpload, payload.upload_id)
        if payload.upload_id
        else db.scalar(
            select(SensorUpload)
            .where(
                SensorUpload.equipment_id == eq.id,
                SensorUpload.status.in_(["imported", "imported_with_warnings"]),
            )
            .order_by(SensorUpload.created_at.desc())
            .limit(1)
        )
    )

    power_rows: list[SensorReading] = []
    if upload:
        power_rows = list(
            db.scalars(
                select(SensorReading)
                .where(
                    SensorReading.upload_id == upload.id,
                    SensorReading.sensor_type == "energy_consumption",
                    SensorReading.is_valid.is_(True),
                    SensorReading.is_duplicate.is_(False),
                    SensorReading.timestamp.is_not(None),
                    SensorReading.numeric_value.is_not(None),
                )
                .order_by(SensorReading.timestamp.asc())
            ).all()
        )

    specs = eq.specifications or {}
    rated_kw = float(specs.get("supply_fan_kw", 15.5))
    period_days = {"daily": 1, "weekly": 7, "monthly": 30}[payload.period_granularity]

    assumptions: list[str] = [
        f"Carbon emission factor: {cfg.emission_factor_kg_co2e_per_kwh} kg CO2e/kWh ({cfg.source_reference}).",
    ]
    trend_series: list[dict[str, Any]] = []

    if power_rows:
        kw_vals = np.array([float(r.numeric_value) for r in power_rows], dtype=float)  # type: ignore[arg-type]
        mean_kw = float(np.mean(kw_vals))
        baseline_kw = float(np.percentile(kw_vals, 25))
        total_energy_kwh = round(mean_kw * payload.operating_hours_per_day * period_days, 2)
        baseline_expected_kwh = round(min(rated_kw, baseline_kw) * payload.operating_hours_per_day * period_days, 2)
        assumptions.append(
            f"Derived from {len(power_rows)} measured power reading(s) (mean {mean_kw:.2f} kW) scaled to {payload.operating_hours_per_day} hrs/day x {period_days} day(s)."
        )
        for r in power_rows[:40]:
            trend_series.append(
                {
                    "timestamp": r.timestamp.isoformat(),  # type: ignore[union-attr]
                    "power_kw": round(float(r.numeric_value), 3),  # type: ignore[arg-type]
                    "estimated_hourly_co2_kg": round(float(r.numeric_value) * cfg.emission_factor_kg_co2e_per_kwh, 3),  # type: ignore[arg-type]
                }
            )
    else:
        total_energy_kwh = round(rated_kw * payload.operating_hours_per_day * period_days, 2)
        baseline_expected_kwh = round(rated_kw * 0.90 * payload.operating_hours_per_day * period_days, 2)
        assumptions.append(
            f"No measured energy_consumption sensor data found; estimated from asset rated power ({rated_kw} kW) — labeled as estimate."
        )

    wastage_kwh = round(max(0.0, total_energy_kwh - baseline_expected_kwh), 2)
    carbon_kg = round(total_energy_kwh * cfg.emission_factor_kg_co2e_per_kwh, 2)
    efficiency_pct = round(
        max(10.0, min(100.0, (baseline_expected_kwh / max(total_energy_kwh, 1e-3)) * 100.0)),
        1,
    )

    # Compare before and after maintenance if feedback readings exist
    before_kwh = None
    after_kwh = None
    latest_fb = db.scalar(
        select(MaintenanceOutcomeFeedback)
        .where(MaintenanceOutcomeFeedback.equipment_id == eq.id)
        .order_by(MaintenanceOutcomeFeedback.created_at.desc())
        .limit(1)
    )
    if latest_fb and latest_fb.before_readings and latest_fb.after_readings:
        b_kw = next(
            (float(v) for k, v in latest_fb.before_readings.items() if "kw" in k.lower() or "power" in k.lower()),
            None,
        )
        a_kw = next(
            (float(v) for k, v in latest_fb.after_readings.items() if "kw" in k.lower() or "power" in k.lower()),
            None,
        )
        if b_kw is not None and a_kw is not None:
            before_kwh = round(b_kw * payload.operating_hours_per_day * period_days, 2)
            after_kwh = round(a_kw * payload.operating_hours_per_day * period_days, 2)

    # Potential savings from latest simulated scenarios (Module 14)
    sim_runs = list(
        db.scalars(
            select(CounterfactualScenarioRun)
            .where(CounterfactualScenarioRun.equipment_id == eq.id)
            .order_by(CounterfactualScenarioRun.created_at.desc())
            .limit(6)
        ).all()
    )
    potential_savings = wastage_kwh
    if sim_runs:
        deltas = [
            -float(s.estimated_outcomes.get("energy_delta_kwh", {}).get("p50_median", 0.0))
            for s in sim_runs
        ]
        max_save = max(deltas, default=0.0)
        if max_save > 0:
            potential_savings = round(max_save, 2)

    rec = EnergyCarbonRecord(
        equipment_id=eq.id,
        upload_id=upload.id if upload else None,
        period_granularity=payload.period_granularity,
        total_energy_kwh=total_energy_kwh,
        baseline_expected_kwh=baseline_expected_kwh,
        estimated_wastage_kwh=wastage_kwh,
        estimated_carbon_kg_co2e=carbon_kg,
        efficiency_score_pct=efficiency_pct,
        before_maintenance_kwh=before_kwh,
        after_maintenance_kwh=after_kwh,
        potential_savings_kwh=potential_savings,
        trend_series=trend_series,
        assumptions=assumptions,
        emission_factor_used=cfg.emission_factor_kg_co2e_per_kwh,
        emission_factor_source=cfg.source_reference,
        is_estimated=True,
        created_by=user_id,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def get_equipment_comparison(db: Session) -> list[EquipmentEnergyComparisonItem]:
    equipments = list(db.scalars(select(Equipment).where(Equipment.is_archived.is_(False))).all())
    items: list[EquipmentEnergyComparisonItem] = []
    for eq in equipments:
        latest = db.scalar(
            select(EnergyCarbonRecord)
            .where(EnergyCarbonRecord.equipment_id == eq.id)
            .order_by(EnergyCarbonRecord.created_at.desc())
            .limit(1)
        )
        if latest:
            items.append(
                EquipmentEnergyComparisonItem(
                    equipment_id=eq.id,
                    asset_id=eq.asset_id,
                    equipment_name=eq.name,
                    total_energy_kwh=latest.total_energy_kwh,
                    estimated_wastage_kwh=latest.estimated_wastage_kwh,
                    estimated_carbon_kg_co2e=latest.estimated_carbon_kg_co2e,
                    efficiency_score_pct=latest.efficiency_score_pct,
                )
            )
    return items
