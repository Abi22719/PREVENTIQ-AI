def test_counterfactual_simulator_monte_carlo_sensitivity_and_comparison(
    client, fm_headers, tech_headers
):
    eq_res = client.post(
        "/api/v1/equipment",
        headers=fm_headers,
        json={
            "asset_id": "AHU-SIM-01",
            "name": "Simulator Test AHU",
            "category": "AHU",
            "manufacturer": "Carrier",
            "model": "39HQ",
            "location": "West Wing",
            "installation_date": "2024-04-01",
        },
    )
    assert eq_res.status_code == 201
    eq_id = eq_res.json()["id"]

    cmp_res = client.post(
        "/api/v1/simulator/compare",
        headers=tech_headers,
        json={
            "equipment_id": eq_id,
            "horizon_days": 30,
            "electricity_rate_per_kwh": 0.15,
            "monte_carlo_iterations": 200,
        },
    )
    assert cmp_res.status_code == 201, cmp_res.text
    scenarios = cmp_res.json()
    assert len(scenarios) == 5

    for sc in scenarios:
        assert sc["is_simulated"] is True
        assert sc["estimated_outcomes"]["is_simulated"] is True
        assert "SIMULATED ESTIMATE" in sc["simulation_disclaimer"]
        cost_range = sc["estimated_outcomes"]["simulated_total_cost_usd"]
        assert cost_range["p10"] <= cost_range["p50_median"] <= cost_range["p90"]
        assert len(sc["sensitivity_analysis"]) == 3

    saved = client.get(f"/api/v1/simulator/scenarios?equipment_id={eq_id}", headers=tech_headers)
    assert saved.status_code == 200
    assert len(saved.json()) == 5
