def test_knowledge_graph_propagation_verified_vs_hypothetical_and_admin_edits(
    client, admin_headers, tech_headers
):
    graphs_res = client.get("/api/v1/knowledge-graph", headers=tech_headers)
    assert graphs_res.status_code == 200, graphs_res.text
    graphs = graphs_res.json()
    assert len(graphs) >= 1
    kg = graphs[0]
    assert kg["version_tag"] == "AHU-KG-v1.0"

    # Trace fault propagation from filter restriction
    prop_res = client.get(
        f"/api/v1/knowledge-graph/{kg['id']}/propagation?source_node_key=fault:filter_restriction",
        headers=tech_headers,
    )
    assert prop_res.status_code == 200, prop_res.text
    prop = prop_res.json()
    assert prop["reachable_nodes_count"] >= 4
    assert any(p["contains_hypothetical_edge"] is False for p in prop["paths"])
    assert any(p["contains_hypothetical_edge"] is True for p in prop["paths"])
    assert "must NOT be assumed physically valid" in prop["physics_validity_note"]

    # Technician cannot add edges; Admin can add a documented edge
    tech_add = client.post(
        f"/api/v1/knowledge-graph/{kg['id']}/edges",
        headers=tech_headers,
        json={
            "source_node_key": "comp:damper",
            "target_node_key": "comp:coil",
            "relationship_type": "propagates_to",
            "verification_status": "hypothetical",
            "source_reference": "Tech note",
        },
    )
    assert tech_add.status_code == 403

    admin_add = client.post(
        f"/api/v1/knowledge-graph/{kg['id']}/edges",
        headers=admin_headers,
        json={
            "source_node_key": "comp:damper",
            "target_node_key": "comp:coil",
            "relationship_type": "propagates_to",
            "verification_status": "hypothetical",
            "source_reference": "Admin engineering review",
        },
    )
    assert admin_add.status_code == 201

    # Self-loop rejected as physically invalid
    self_loop = client.post(
        f"/api/v1/knowledge-graph/{kg['id']}/edges",
        headers=admin_headers,
        json={
            "source_node_key": "comp:fan",
            "target_node_key": "comp:fan",
            "relationship_type": "propagates_to",
            "verification_status": "hypothetical",
            "source_reference": "Invalid test",
        },
    )
    assert self_loop.status_code == 400
