from datetime import datetime, timezone
from typing import Any, Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.auth import Role, User
from app.models.equipment import Equipment, MaintenanceRecord
from app.models.operations import (
    SparePartInventory,
    TechnicianAvailability,
    WorkOrder,
    WorkOrderAuditLog,
)
from app.models.optimizer import MaintenanceOptimizationRun
from app.schemas.operations import (
    ManagerWorkOrderActionRequest,
    SparePartCreateOrUpdate,
    TechnicianAvailabilityOut,
    TechnicianAvailabilityUpdate,
    TechnicianWorkOrderUpdateRequest,
    WorkOrderCreateRequest,
)
from app.services import governance_service


DEFAULT_SPARE_PARTS = [
    ("FLT-MERV13-24X24", "MERV-13 Pleated Filter Bank (Pack of 4)", "filter", 12, 4, 145.0, "Warehouse Bay A2"),
    ("FAN-BELT-BX52", "Industrial V-Belt BX52", "fan", 8, 2, 42.0, "Warehouse Bay B1"),
    ("FAN-BRG-SKF6208", "Supply Fan Shaft Ball Bearing SKF-6208", "fan", 5, 2, 118.0, "Warehouse Bay B1"),
    ("VLV-ACT-LM24A", "Modulating Valve / Damper Actuator 24V", "valve", 4, 1, 265.0, "Controls Locker C3"),
    ("DMP-LINK-KIT", "Damper Linkage & Blade Seal Kit", "damper", 6, 2, 85.0, "Warehouse Bay C1"),
    ("COIL-CLEAN-5G", "Non-Acidic Cooling Coil Cleaner (5 Gal)", "coil", 7, 2, 74.0, "Chemical Storage D1"),
    ("SNS-TEMP-PT1000", "Duct Averaging Temp Sensor PT1000", "sensor", 9, 3, 130.0, "Controls Locker C3"),
]


def seed_operations_sample_data(db: Session) -> None:
    if db.scalar(select(SparePartInventory.id).limit(1)) is None:
        for pn, name, ctype, qty, reord, cost, loc in DEFAULT_SPARE_PARTS:
            db.add(
                SparePartInventory(
                    part_number=pn,
                    name=name,
                    component_type=ctype,
                    quantity_on_hand=qty,
                    reorder_level=reord,
                    unit_cost_usd=cost,
                    location=loc,
                )
            )
        db.commit()

    # Ensure every Technician user has an availability record
    tech_users = list(
        db.scalars(
            select(User).join(Role).where(Role.name == "Technician", User.account_status == "active")
        ).all()
    )
    changed = False
    for u in tech_users:
        if not db.scalar(select(TechnicianAvailability).where(TechnicianAvailability.user_id == u.id)):
            db.add(
                TechnicianAvailability(
                    user_id=u.id,
                    is_available=True,
                    available_hours_per_week=40.0,
                    skills=["AHU", "filter", "fan", "coil", "damper", "valve", "sensor"],
                    current_shift="Day (08:00-16:00)",
                )
            )
            changed = True
    if changed:
        db.commit()


def list_technicians_with_availability(db: Session) -> list[TechnicianAvailabilityOut]:
    seed_operations_sample_data(db)
    rows = list(db.scalars(select(TechnicianAvailability)).all())
    out = []
    for r in rows:
        u = db.get(User, r.user_id)
        out.append(
            TechnicianAvailabilityOut(
                id=r.id,
                user_id=r.user_id,
                is_available=r.is_available,
                available_hours_per_week=r.available_hours_per_week,
                skills=r.skills,
                current_shift=r.current_shift,
                updated_at=r.updated_at,
                user_name=u.full_name if u else None,
                user_email=u.email if u else None,
            )
        )
    return out


def update_technician_availability(
    db: Session, user_id: int, payload: TechnicianAvailabilityUpdate
) -> TechnicianAvailabilityOut:
    seed_operations_sample_data(db)
    avail = db.scalar(select(TechnicianAvailability).where(TechnicianAvailability.user_id == user_id))
    if not avail:
        avail = TechnicianAvailability(user_id=user_id)
        db.add(avail)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(avail, k, v)
    db.commit()
    db.refresh(avail)
    u = db.get(User, user_id)
    return TechnicianAvailabilityOut(
        id=avail.id,
        user_id=avail.user_id,
        is_available=avail.is_available,
        available_hours_per_week=avail.available_hours_per_week,
        skills=avail.skills,
        current_shift=avail.current_shift,
        updated_at=avail.updated_at,
        user_name=u.full_name if u else None,
        user_email=u.email if u else None,
    )


def upsert_spare_part(db: Session, payload: SparePartCreateOrUpdate) -> SparePartInventory:
    part = db.scalar(select(SparePartInventory).where(SparePartInventory.part_number == payload.part_number))
    if part:
        for k, v in payload.model_dump().items():
            setattr(part, k, v)
    else:
        part = SparePartInventory(**payload.model_dump())
        db.add(part)
    db.commit()
    db.refresh(part)
    return part


def _log_audit(
    db: Session,
    wo: WorkOrder,
    actor_id: int,
    action: str,
    prev_state: dict[str, Any],
    new_state: dict[str, Any],
    note: str = "",
) -> None:
    db.add(
        WorkOrderAuditLog(
            work_order_id=wo.id,
            actor_user_id=actor_id,
            action=action,
            previous_state=prev_state,
            new_state=new_state,
            note=note,
        )
    )


def create_work_order(
    db: Session,
    payload: WorkOrderCreateRequest,
    user_id: int,
) -> WorkOrder:
    eq = db.get(Equipment, payload.equipment_id)
    if not eq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    if payload.optimization_run_id is not None:
        opt_run = db.get(MaintenanceOptimizationRun, payload.optimization_run_id)
        if not opt_run:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Optimization run not found.")
        if opt_run.approval_status != "approved":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot create work order from an unapproved optimization run. Manager approval is required first.",
            )

    wo = WorkOrder(
        work_order_code=f"WO-{uuid.uuid4().hex[:6].upper()}",
        equipment_id=eq.id,
        optimization_run_id=payload.optimization_run_id,
        suspected_issue=payload.suspected_issue.strip(),
        recommended_action=payload.recommended_action.strip(),
        priority=payload.priority,
        status="Open",
        manager_approval_status="pending_approval",
        due_date=payload.due_date,
        scheduled_start=payload.scheduled_start,
        scheduled_end=payload.scheduled_end,
        created_by=user_id,
    )
    db.add(wo)
    db.flush()
    _log_audit(
        db,
        wo,
        actor_id=user_id,
        action="created",
        prev_state={},
        new_state={"status": wo.status, "manager_approval_status": wo.manager_approval_status},
        note=f"Work order created for {eq.asset_id}; awaiting manager approval before technician dispatch.",
    )
    db.commit()
    return get_work_order_or_404(db, wo.id)


def manager_work_order_action(
    db: Session,
    wo_id: int,
    payload: ManagerWorkOrderActionRequest,
    manager_user_id: int,
) -> WorkOrder:
    wo = get_work_order_or_404(db, wo_id)
    prev = {
        "status": wo.status,
        "manager_approval_status": wo.manager_approval_status,
        "assigned_technician_id": wo.assigned_technician_id,
        "due_date": wo.due_date.isoformat(),
    }

    if payload.action == "approve":
        wo.manager_approval_status = "approved"
        wo.approved_by = manager_user_id
    elif payload.action == "reject":
        wo.manager_approval_status = "rejected"
        wo.status = "Cancelled"
    elif payload.action == "cancel":
        wo.status = "Cancelled"
    elif payload.action == "reschedule":
        if payload.due_date:
            wo.due_date = payload.due_date
        if payload.scheduled_start:
            wo.scheduled_start = payload.scheduled_start
        if payload.scheduled_end:
            wo.scheduled_end = payload.scheduled_end
    elif payload.action == "assign":
        if wo.manager_approval_status != "approved":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Manager approval is required before assigning or dispatching a technician.",
            )
        if not payload.assigned_technician_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="assigned_technician_id is required for assignment.",
            )
        tech_user = db.get(User, payload.assigned_technician_id)
        if not tech_user or tech_user.account_status != "active":
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Technician user not found or inactive.")
        avail = db.scalar(
            select(TechnicianAvailability).where(TechnicianAvailability.user_id == tech_user.id)
        )
        if avail and not avail.is_available:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Technician '{tech_user.full_name}' is currently marked unavailable.",
            )
        wo.assigned_technician_id = tech_user.id
        wo.status = "Assigned"
        if payload.scheduled_start:
            wo.scheduled_start = payload.scheduled_start
        if payload.scheduled_end:
            wo.scheduled_end = payload.scheduled_end

    # Allocate spare parts if provided
    if payload.part_allocations:
        allocated_list = list(wo.parts_allocated)
        for alloc in payload.part_allocations:
            part_id = alloc.get("part_id")
            qty = int(alloc.get("quantity", 0))
            if not part_id or qty <= 0:
                continue
            part = db.get(SparePartInventory, part_id)
            if not part:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Spare part #{part_id} not found.")
            if part.quantity_on_hand < qty:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Insufficient inventory for '{part.name}': requested {qty}, available {part.quantity_on_hand}.",
                )
            part.quantity_on_hand -= qty
            allocated_list.append(
                {
                    "part_id": part.id,
                    "part_number": part.part_number,
                    "name": part.name,
                    "quantity": qty,
                }
            )
        wo.parts_allocated = allocated_list

    new_state = {
        "status": wo.status,
        "manager_approval_status": wo.manager_approval_status,
        "assigned_technician_id": wo.assigned_technician_id,
        "due_date": wo.due_date.isoformat(),
    }
    _log_audit(db, wo, actor_id=manager_user_id, action=payload.action, prev_state=prev, new_state=new_state, note=payload.note)
    if payload.action == "assign" and wo.assigned_technician_id:
        governance_service.create_notification(
            db,
            category="work_order_update",
            severity="info",
            title=f"Work Order Assigned: {wo.work_order_code}",
            message=f"Assigned work order for Equipment #{wo.equipment_id}: {wo.suspected_issue}",
            equipment_id=wo.equipment_id,
            user_id=wo.assigned_technician_id,
            link_path="/operations",
        )
    governance_service.record_audit_log(
        db,
        module="operations",
        action=f"work_order_{payload.action}",
        entity_type="work_order",
        entity_id=wo.work_order_code,
        actor_user_id=manager_user_id,
        details=new_state,
    )
    db.commit()
    return get_work_order_or_404(db, wo.id)


def technician_update_work_order(
    db: Session,
    wo_id: int,
    payload: TechnicianWorkOrderUpdateRequest,
    tech_user_id: int,
) -> WorkOrder:
    wo = get_work_order_or_404(db, wo_id)
    if wo.status == "Cancelled":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cancelled work orders cannot be updated.")
    if wo.manager_approval_status != "approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Work order has not been approved by a manager yet.",
        )

    prev = {"status": wo.status, "technician_notes": wo.technician_notes, "findings": wo.findings}

    if payload.technician_notes is not None:
        wo.technician_notes = payload.technician_notes
    if payload.findings is not None:
        wo.findings = payload.findings
    if payload.status is not None:
        wo.status = payload.status
        # Connect completed work order directly to Module 02 equipment maintenance history!
        if payload.status == "Completed" and wo.maintenance_record_id is None:
            mrec = MaintenanceRecord(
                equipment_id=wo.equipment_id,
                performed_by=tech_user_id,
                maintenance_type="corrective",
                title=f"[{wo.work_order_code}] {wo.suspected_issue}",
                description=f"Action: {wo.recommended_action}\nFindings: {wo.findings or 'N/A'}\nNotes: {wo.technician_notes or 'N/A'}",
                performed_at=datetime.now(timezone.utc),
                status="completed",
            )
            db.add(mrec)
            db.flush()
            wo.maintenance_record_id = mrec.id

    new_state = {"status": wo.status, "technician_notes": wo.technician_notes, "findings": wo.findings}
    _log_audit(
        db,
        wo,
        actor_id=tech_user_id,
        action="technician_update",
        prev_state=prev,
        new_state=new_state,
        note=payload.findings or payload.technician_notes or f"Status set to {wo.status}",
    )
    db.commit()
    return get_work_order_or_404(db, wo.id)


def get_work_order_or_404(db: Session, wo_id: int) -> WorkOrder:
    wo = db.scalar(
        select(WorkOrder)
        .options(joinedload(WorkOrder.audit_logs))
        .where(WorkOrder.id == wo_id)
    )
    if not wo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Work order not found.")
    wo.audit_logs.sort(key=lambda a: a.created_at)
    return wo
