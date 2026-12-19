import math
from datetime import date, datetime, timezone
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.bayesian import BayesianDiagnosisSession
from app.models.causal import CausalInvestigation
from app.models.classification import FaultInvestigationCase
from app.models.digital_twin import EquipmentDigitalTwin
from app.models.equipment import Equipment, EquipmentComponent, MaintenanceRecord
from app.models.fault_detection import FaultDetectionRun
from app.models.forecasting import SensorForecastRun
from app.models.ingestion import SensorUpload
from app.models.learning import MaintenanceOutcomeFeedback
from app.models.operations import WorkOrder
from app.models.optimizer import MaintenanceOptimizationRun
from app.models.preprocessing import EquipmentFeatureSummary
from app.models.quality import QualityReport
from app.models.simulator import CounterfactualScenarioRun
from app.services import governance_service
from app.schemas.equipment import (
    ComponentCreate,
    ComponentUpdate,
    EquipmentCreate,
    EquipmentDetailOut,
    EquipmentListResponse,
    EquipmentSummaryOut,
    EquipmentUpdate,
    MaintenanceCreate,
)


def seed_sample_equipment_if_empty(db: Session) -> None:
    """Seed one realistic AHU with standard components if equipment table is empty."""
    if db.scalar(select(Equipment.id).limit(1)) is not None:
        return

    ahu = Equipment(
        asset_id="AHU-BLDG1-01",
        name="Main Tower North Supply AHU-01",
        category="AHU",
        manufacturer="Trane",
        model="ClimateChanger CSAA-040",
        serial_number="TRN-2023-88412",
        location="Building A - Roof Mechanical Penthouse",
        installation_date=date(2023, 5, 14),
        operating_status="operational",
        specifications={
            "rated_airflow_cfm": 24000,
            "supply_fan_kw": 22.5,
            "cooling_coil_rows": 6,
            "filter_grade": "MERV-13",
        },
        notes="Primary air handling unit serving floors 1-6 north zone.",
    )
    db.add(ahu)
    db.flush()

    components = [
        ("Pre-Filter Bank MERV-8", "filter", "Camfil", "30/30 Dual-9", "healthy"),
        ("Chilled Water Cooling Coil", "coil", "Trane", "CW-6R-40", "healthy"),
        ("Outside Air Intake Damper", "damper", "Belimo", "LM24A-SR", "healthy"),
        ("Supply Centrifugal Fan", "fan", "ebm-papst", "EC-450-VFD", "healthy"),
        ("Chilled Water Modulating Valve", "valve", "Siemens", "VVF42.65", "healthy"),
        ("Supply Air Temperature Sensor", "sensor", "Honeywell", "C7041B2005", "healthy"),
    ]
    for name, ctype, mfg, mdl, st in components:
        db.add(
            EquipmentComponent(
                equipment_id=ahu.id,
                name=name,
                component_type=ctype,
                manufacturer=mfg,
                model=mdl,
                status=st,
                installed_at=date(2023, 5, 14),
            )
        )

    chiller = Equipment(
        asset_id="CHILLER-PLANT-01",
        name="Central Centrifugal Chiller #1",
        category="chiller",
        manufacturer="York",
        model="YK-EP-750",
        serial_number="YRK-2022-41902",
        location="Central Plant - Basement Level B1",
        installation_date=date(2022, 11, 2),
        operating_status="operational",
        specifications={
            "rated_tons": 750,
            "refrigerant": "R-134a",
            "chw_supply_setpoint_c": 6.7,
        },
        notes="Primary chilled water plant serving North and South AHU loops.",
    )
    db.add(chiller)
    db.flush()

    for cname, ctype, cmfg, cmdl in [
        ("Evaporator Tube Bundle", "coil", "York", "EVAP-750"),
        ("Condenser Water Isolation Valve", "valve", "Belimo", "BF24-MFT"),
        ("Compressor Bearing Vibration Sensor", "sensor", "SKF", "CMSS-2200"),
    ]:
        db.add(
            EquipmentComponent(
                equipment_id=chiller.id,
                name=cname,
                component_type=ctype,
                manufacturer=cmfg,
                model=cmdl,
                status="healthy",
                installed_at=date(2022, 11, 2),
            )
        )

    db.add(
        MaintenanceRecord(
            equipment_id=ahu.id,
            maintenance_type="preventive",
            title="Quarterly MERV-13 filter inspection & coil wash",
            description="Inspected differential pressure across pre-filter bank; cleaned cooling coil fins.",
            status="completed",
            next_due_at=date(2027, 3, 15),
        )
    )
    db.commit()


def list_equipment(
    db: Session,
    q: Optional[str] = None,
    category: Optional[str] = None,
    operating_status: Optional[str] = None,
    include_archived: bool = False,
    page: int = 1,
    page_size: int = 12,
) -> EquipmentListResponse:
    stmt = select(Equipment)
    if not include_archived:
        stmt = stmt.where(Equipment.is_archived.is_(False))
    if category:
        stmt = stmt.where(Equipment.category == category)
    if operating_status:
        stmt = stmt.where(Equipment.operating_status == operating_status)
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Equipment.name.ilike(pattern),
                Equipment.asset_id.ilike(pattern),
                Equipment.manufacturer.ilike(pattern),
                Equipment.model.ilike(pattern),
                Equipment.location.ilike(pattern),
            )
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    total_pages = max(1, math.ceil(total / page_size))
    offset = (page - 1) * page_size

    items_db = db.scalars(
        stmt.order_by(Equipment.updated_at.desc()).offset(offset).limit(page_size)
    ).all()

    summaries: list[EquipmentSummaryOut] = []
    for eq in items_db:
        comp_count = db.scalar(
            select(func.count(EquipmentComponent.id)).where(EquipmentComponent.equipment_id == eq.id)
        ) or 0
        upload_count = db.scalar(
            select(func.count(SensorUpload.id)).where(SensorUpload.equipment_id == eq.id)
        ) or 0
        latest_q = db.scalar(
            select(QualityReport.overall_score)
            .where(QualityReport.equipment_id == eq.id)
            .order_by(QualityReport.analyzed_at.desc())
            .limit(1)
        )
        summaries.append(
            EquipmentSummaryOut(
                id=eq.id,
                asset_id=eq.asset_id,
                name=eq.name,
                category=eq.category,
                manufacturer=eq.manufacturer,
                model=eq.model,
                serial_number=eq.serial_number,
                location=eq.location,
                installation_date=eq.installation_date,
                operating_status=eq.operating_status,
                is_archived=eq.is_archived,
                created_at=eq.created_at,
                updated_at=eq.updated_at,
                component_count=comp_count,
                upload_count=upload_count,
                latest_quality_score=latest_q,
            )
        )

    return EquipmentListResponse(
        items=summaries,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_equipment_or_404(db: Session, equipment_id: int) -> Equipment:
    eq = db.scalar(
        select(Equipment)
        .options(
            joinedload(Equipment.components),
            joinedload(Equipment.maintenance_records),
            joinedload(Equipment.sensor_uploads),
        )
        .where(Equipment.id == equipment_id)
    )
    if not eq:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Equipment with id {equipment_id} not found.",
        )
    return eq


def get_equipment_detail(db: Session, equipment_id: int) -> EquipmentDetailOut:
    eq = get_equipment_or_404(db, equipment_id)
    latest_report = db.scalar(
        select(QualityReport)
        .where(QualityReport.equipment_id == eq.id)
        .order_by(QualityReport.analyzed_at.desc())
        .limit(1)
    )
    feature_summary_row = db.scalar(
        select(EquipmentFeatureSummary).where(EquipmentFeatureSummary.equipment_id == eq.id)
    )
    feature_summary = None
    if feature_summary_row:
        feature_summary = {
            "run_id": feature_summary_row.run_id,
            "feature_count": feature_summary_row.feature_count,
            "sample_count": feature_summary_row.sample_count,
            "time_range_start": feature_summary_row.time_range_start,
            "time_range_end": feature_summary_row.time_range_end,
            "top_features": feature_summary_row.top_features,
            "updated_at": feature_summary_row.updated_at,
        }

    sorted_uploads = sorted(eq.sensor_uploads, key=lambda u: u.created_at, reverse=True)
    sorted_maint = sorted(eq.maintenance_records, key=lambda m: m.performed_at, reverse=True)

    # Connected lifecycle summary across Modules 06–18
    latest_det = db.scalar(
        select(FaultDetectionRun)
        .where(FaultDetectionRun.equipment_id == eq.id)
        .order_by(FaultDetectionRun.created_at.desc())
        .limit(1)
    )
    open_cases_count = db.scalar(
        select(func.count(FaultInvestigationCase.id)).where(
            FaultInvestigationCase.equipment_id == eq.id,
            FaultInvestigationCase.investigation_status == "pending_review",
        )
    ) or 0
    unknown_cases_count = db.scalar(
        select(func.count(FaultInvestigationCase.id)).where(
            FaultInvestigationCase.equipment_id == eq.id,
            FaultInvestigationCase.is_open_set_unknown.is_(True),
        )
    ) or 0
    latest_forecast = db.scalar(
        select(SensorForecastRun)
        .where(SensorForecastRun.equipment_id == eq.id)
        .order_by(SensorForecastRun.created_at.desc())
        .limit(1)
    )
    latest_causal = db.scalar(
        select(CausalInvestigation)
        .where(CausalInvestigation.equipment_id == eq.id)
        .order_by(CausalInvestigation.created_at.desc())
        .limit(1)
    )
    latest_bayes = db.scalar(
        select(BayesianDiagnosisSession)
        .where(BayesianDiagnosisSession.equipment_id == eq.id)
        .order_by(BayesianDiagnosisSession.updated_at.desc())
        .limit(1)
    )
    twin = db.scalar(
        select(EquipmentDigitalTwin).where(EquipmentDigitalTwin.equipment_id == eq.id)
    )
    sim_count = db.scalar(
        select(func.count(CounterfactualScenarioRun.id)).where(
            CounterfactualScenarioRun.equipment_id == eq.id
        )
    ) or 0
    latest_opt = db.scalar(
        select(MaintenanceOptimizationRun)
        .where(MaintenanceOptimizationRun.equipment_id == eq.id)
        .order_by(MaintenanceOptimizationRun.created_at.desc())
        .limit(1)
    )
    active_wo_count = db.scalar(
        select(func.count(WorkOrder.id)).where(
            WorkOrder.equipment_id == eq.id,
            WorkOrder.status.in_(["Open", "Assigned", "In Progress"]),
        )
    ) or 0
    verified_outcomes_count = db.scalar(
        select(func.count(MaintenanceOutcomeFeedback.id)).where(
            MaintenanceOutcomeFeedback.equipment_id == eq.id,
            MaintenanceOutcomeFeedback.is_ground_truth_verified.is_(True),
        )
    ) or 0

    lifecycle_summary = {
        "latest_detection_condition": latest_det.overall_condition if latest_det else None,
        "latest_anomaly_count": latest_det.anomaly_count if latest_det else 0,
        "pending_investigation_cases": open_cases_count,
        "unknown_pattern_cases": unknown_cases_count,
        "latest_forecast_risk": latest_forecast.risk_trend if latest_forecast else None,
        "latest_causal_investigation_id": latest_causal.id if latest_causal else None,
        "latest_bayesian_session_id": latest_bayes.id if latest_bayes else None,
        "digital_twin_sync_status": twin.sync_status if twin else "not_initialized",
        "saved_simulations_count": sim_count,
        "latest_optimization_status": latest_opt.approval_status if latest_opt else None,
        "latest_optimization_option": latest_opt.recommended_option_code if latest_opt else None,
        "active_work_orders": active_wo_count,
        "verified_outcomes_count": verified_outcomes_count,
    }

    return EquipmentDetailOut(
        id=eq.id,
        asset_id=eq.asset_id,
        name=eq.name,
        category=eq.category,
        manufacturer=eq.manufacturer,
        model=eq.model,
        serial_number=eq.serial_number,
        location=eq.location,
        installation_date=eq.installation_date,
        operating_status=eq.operating_status,
        is_archived=eq.is_archived,
        specifications=eq.specifications,
        notes=eq.notes,
        created_by=eq.created_by,
        created_at=eq.created_at,
        updated_at=eq.updated_at,
        components=eq.components,  # type: ignore[arg-type]
        maintenance_records=sorted_maint,  # type: ignore[arg-type]
        sensor_uploads=sorted_uploads,  # type: ignore[arg-type]
        latest_quality_score=latest_report.overall_score if latest_report else None,
        latest_trust_grade=latest_report.trust_grade if latest_report else None,
        feature_summary=feature_summary,
        lifecycle_summary=lifecycle_summary,
    )


def create_equipment(db: Session, payload: EquipmentCreate, user_id: int) -> EquipmentDetailOut:
    existing = db.scalar(select(Equipment).where(Equipment.asset_id == payload.asset_id))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Equipment with asset_id '{payload.asset_id}' already exists.",
        )

    eq = Equipment(
        asset_id=payload.asset_id,
        name=payload.name.strip(),
        category=payload.category,
        manufacturer=payload.manufacturer.strip(),
        model=payload.model.strip(),
        serial_number=payload.serial_number.strip() if payload.serial_number else None,
        location=payload.location.strip(),
        installation_date=payload.installation_date,
        operating_status=payload.operating_status,
        is_archived=(payload.operating_status == "archived"),
        specifications=payload.specifications,
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(eq)
    db.flush()

    for comp in payload.components:
        db.add(
            EquipmentComponent(
                equipment_id=eq.id,
                name=comp.name.strip(),
                component_type=comp.component_type,
                manufacturer=comp.manufacturer,
                model=comp.model,
                status=comp.status,
                installed_at=comp.installed_at,
                notes=comp.notes,
            )
        )

    governance_service.record_audit_log(
        db,
        module="equipment",
        action="register_asset",
        entity_type="equipment",
        entity_id=eq.id,
        actor_user_id=user_id,
        details={"asset_id": eq.asset_id, "category": eq.category},
    )
    db.commit()
    return get_equipment_detail(db, eq.id)


def update_equipment(db: Session, equipment_id: int, payload: EquipmentUpdate) -> EquipmentDetailOut:
    eq = get_equipment_or_404(db, equipment_id)
    for field, val in payload.model_dump(exclude_unset=True).items():
        if isinstance(val, str):
            val = val.strip()
        setattr(eq, field, val)
    if payload.operating_status == "archived":
        eq.is_archived = True
    elif payload.operating_status and payload.operating_status != "archived":
        eq.is_archived = False

    governance_service.record_audit_log(
        db,
        module="equipment",
        action="update_asset",
        entity_type="equipment",
        entity_id=eq.id,
        details={"asset_id": eq.asset_id, "operating_status": eq.operating_status},
    )
    db.commit()
    return get_equipment_detail(db, eq.id)


def archive_equipment(db: Session, equipment_id: int) -> EquipmentDetailOut:
    eq = get_equipment_or_404(db, equipment_id)
    eq.is_archived = True
    eq.operating_status = "archived"
    governance_service.record_audit_log(
        db,
        module="equipment",
        action="archive_asset",
        entity_type="equipment",
        entity_id=eq.id,
        details={"asset_id": eq.asset_id},
    )
    db.commit()
    return get_equipment_detail(db, eq.id)


def restore_equipment(db: Session, equipment_id: int) -> EquipmentDetailOut:
    eq = get_equipment_or_404(db, equipment_id)
    eq.is_archived = False
    if eq.operating_status == "archived":
        eq.operating_status = "operational"
    governance_service.record_audit_log(
        db,
        module="equipment",
        action="restore_asset",
        entity_type="equipment",
        entity_id=eq.id,
        details={"asset_id": eq.asset_id},
    )
    db.commit()
    return get_equipment_detail(db, eq.id)


def add_component(db: Session, equipment_id: int, payload: ComponentCreate) -> EquipmentComponent:
    get_equipment_or_404(db, equipment_id)
    comp = EquipmentComponent(
        equipment_id=equipment_id,
        name=payload.name.strip(),
        component_type=payload.component_type,
        manufacturer=payload.manufacturer,
        model=payload.model,
        status=payload.status,
        installed_at=payload.installed_at,
        notes=payload.notes,
    )
    db.add(comp)
    db.commit()
    db.refresh(comp)
    return comp


def update_component(
    db: Session, equipment_id: int, component_id: int, payload: ComponentUpdate
) -> EquipmentComponent:
    comp = db.scalar(
        select(EquipmentComponent).where(
            EquipmentComponent.id == component_id,
            EquipmentComponent.equipment_id == equipment_id,
        )
    )
    if not comp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Component not found.")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(comp, field, val)
    db.commit()
    db.refresh(comp)
    return comp


def delete_component(db: Session, equipment_id: int, component_id: int) -> None:
    comp = db.scalar(
        select(EquipmentComponent).where(
            EquipmentComponent.id == component_id,
            EquipmentComponent.equipment_id == equipment_id,
        )
    )
    if not comp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Component not found.")
    db.delete(comp)
    db.commit()


def add_maintenance_record(
    db: Session, equipment_id: int, payload: MaintenanceCreate, user_id: int
) -> MaintenanceRecord:
    get_equipment_or_404(db, equipment_id)
    if payload.component_id is not None:
        comp = db.scalar(
            select(EquipmentComponent).where(
                EquipmentComponent.id == payload.component_id,
                EquipmentComponent.equipment_id == equipment_id,
            )
        )
        if not comp:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Specified component does not belong to this equipment.",
            )

    rec = MaintenanceRecord(
        equipment_id=equipment_id,
        component_id=payload.component_id,
        performed_by=user_id,
        maintenance_type=payload.maintenance_type,
        title=payload.title.strip(),
        description=payload.description,
        performed_at=payload.performed_at or datetime.now(timezone.utc),
        next_due_at=payload.next_due_at,
        status=payload.status,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec
