def test_equipment_crud_components_maintenance_and_rbac(client, fm_headers, tech_headers):
    # Technician cannot register new equipment
    tech_create = client.post(
        "/api/v1/equipment",
        headers=tech_headers,
        json={
            "asset_id": "CHILLER-01",
            "name": "Blocked Chiller",
            "category": "chiller",
            "manufacturer": "York",
            "model": "YK-500",
            "location": "Basement",
            "installation_date": "2024-03-01",
        },
    )
    assert tech_create.status_code == 403

    # Facility Manager registers an AHU with components
    create_res = client.post(
        "/api/v1/equipment",
        headers=fm_headers,
        json={
            "asset_id": "AHU-TEST-01",
            "name": "East Wing Primary AHU",
            "category": "AHU",
            "manufacturer": "Carrier",
            "model": "39HQ-10",
            "location": "Building East Roof",
            "installation_date": "2024-06-10",
            "operating_status": "operational",
            "components": [
                {"name": "Bag Filter", "component_type": "filter", "status": "healthy"},
                {"name": "Cooling Coil", "component_type": "coil", "status": "healthy"},
                {"name": "Supply Fan", "component_type": "fan", "status": "healthy"},
            ],
        },
    )
    assert create_res.status_code == 201, create_res.text
    eq = create_res.json()
    eq_id = eq["id"]
    assert len(eq["components"]) == 3

    # Technician can view detail and log maintenance
    detail_res = client.get(f"/api/v1/equipment/{eq_id}", headers=tech_headers)
    assert detail_res.status_code == 200

    maint_res = client.post(
        f"/api/v1/equipment/{eq_id}/maintenance",
        headers=tech_headers,
        json={
            "title": "Inspected bag filter differential pressure",
            "maintenance_type": "inspection",
            "description": "Filter pressure drop within nominal range.",
        },
    )
    assert maint_res.status_code == 201

    # Search, filter & pagination
    search_res = client.get("/api/v1/equipment?q=East Wing&category=AHU&page=1&page_size=5", headers=tech_headers)
    assert search_res.status_code == 200
    assert search_res.json()["total"] >= 1

    # Technician cannot archive; Facility Manager can archive & restore
    tech_arch = client.post(f"/api/v1/equipment/{eq_id}/archive", headers=tech_headers)
    assert tech_arch.status_code == 403

    fm_arch = client.post(f"/api/v1/equipment/{eq_id}/archive", headers=fm_headers)
    assert fm_arch.status_code == 200
    assert fm_arch.json()["is_archived"] is True

    # Excluded from default list, visible with include_archived=true
    default_list = client.get("/api/v1/equipment?q=AHU-TEST-01", headers=fm_headers)
    assert default_list.json()["total"] == 0

    archived_list = client.get("/api/v1/equipment?q=AHU-TEST-01&include_archived=true", headers=fm_headers)
    assert archived_list.json()["total"] == 1

    fm_restore = client.post(f"/api/v1/equipment/{eq_id}/restore", headers=fm_headers)
    assert fm_restore.status_code == 200
    assert fm_restore.json()["is_archived"] is False
