def test_work_order_approval_gate_assignment_inventory_audit_and_history(
    client, fm_headers, tech_headers
):
    eq_res = client.post(
        "/api/v1/equipment",
        headers=fm_headers,
        json={
            "asset_id": "AHU-OPS-01",
            "name": "Operations Test AHU",
            "category": "AHU",
            "manufacturer": "Carrier",
            "model": "39HQ",
            "location": "East Wing",
            "installation_date": "2024-04-15",
        },
    )
    assert eq_res.status_code == 201
    eq_id = eq_res.json()["id"]

    techs = client.get("/api/v1/operations/technicians", headers=fm_headers).json()
    assert len(techs) >= 1
    tech_user_id = techs[0]["user_id"]

    parts = client.get("/api/v1/operations/inventory", headers=fm_headers).json()
    assert len(parts) >= 1
    filter_part = parts[0]
    initial_qty = filter_part["quantity_on_hand"]

    # Manager creates work order (starts as Open, pending_approval)
    wo_res = client.post(
        "/api/v1/operations/work-orders",
        headers=fm_headers,
        json={
            "equipment_id": eq_id,
            "suspected_issue": "Filter restriction on pre-filter bank",
            "recommended_action": "Replace MERV-13 filter bank",
            "priority": "high",
            "due_date": "2026-12-26",
        },
    )
    assert wo_res.status_code == 201, wo_res.text
    wo_id = wo_res.json()["id"]

    # Assigning technician before manager approval MUST be blocked
    early_assign = client.post(
        f"/api/v1/operations/work-orders/{wo_id}/manager-action",
        headers=fm_headers,
        json={"action": "assign", "assigned_technician_id": tech_user_id},
    )
    assert early_assign.status_code == 400
    assert "Manager approval is required" in early_assign.json()["detail"]

    # Manager approves, then assigns technician + allocates 1 spare part
    app_res = client.post(
        f"/api/v1/operations/work-orders/{wo_id}/manager-action",
        headers=fm_headers,
        json={"action": "approve", "note": "Approved for immediate service"},
    )
    assert app_res.status_code == 200

    assign_res = client.post(
        f"/api/v1/operations/work-orders/{wo_id}/manager-action",
        headers=fm_headers,
        json={
            "action": "assign",
            "assigned_technician_id": tech_user_id,
            "part_allocations": [{"part_id": filter_part["id"], "quantity": 1}],
            "note": "Assigned to field tech with 1 filter pack",
        },
    )
    assert assign_res.status_code == 200, assign_res.text
    assert assign_res.json()["status"] == "Assigned"
    assert len(assign_res.json()["parts_allocated"]) == 1

    # Verify inventory decremented
    updated_parts = client.get("/api/v1/operations/inventory", headers=fm_headers).json()
    updated_filter = next(p for p in updated_parts if p["id"] == filter_part["id"])
    assert updated_filter["quantity_on_hand"] == initial_qty - 1

    # Technician progresses and completes work order -> connects to Module 02 maintenance history
    comp_res = client.patch(
        f"/api/v1/operations/work-orders/{wo_id}/technician-update",
        headers=tech_headers,
        json={
            "status": "Completed",
            "technician_notes": "Replaced loaded filter media.",
            "findings": "Confirmed particulate loading across filter bank.",
        },
    )
    assert comp_res.status_code == 200, comp_res.text
    completed_wo = comp_res.json()
    assert completed_wo["status"] == "Completed"
    assert completed_wo["maintenance_record_id"] is not None
    assert len(completed_wo["audit_logs"]) >= 4

    # Check Module 02 equipment maintenance history reflects completed work order
    hist_res = client.get(f"/api/v1/equipment/{eq_id}/maintenance", headers=tech_headers)
    assert hist_res.status_code == 200
    assert any(completed_wo["work_order_code"] in m["title"] for m in hist_res.json())
