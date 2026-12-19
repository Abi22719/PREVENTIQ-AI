def test_bayesian_sequential_updates_missing_and_conflicting_evidence(
    client, fm_headers, tech_headers
):
    eq_res = client.post(
        "/api/v1/equipment",
        headers=fm_headers,
        json={
            "asset_id": "AHU-BAYES-01",
            "name": "Bayesian Test AHU",
            "category": "AHU",
            "manufacturer": "Trane",
            "model": "CSAA-50",
            "location": "North Plant",
            "installation_date": "2024-03-01",
        },
    )
    assert eq_res.status_code == 201
    eq_id = eq_res.json()["id"]

    # Initialize Bayesian session with partial sensor evidence (missing vibration/valve handled safely)
    # and conflicting evidence (high static pressure favors filter_restriction, high vibration favors fan_degradation)
    sess_res = client.post(
        "/api/v1/bayesian/sessions",
        headers=tech_headers,
        json={
            "equipment_id": eq_id,
            "sensor_evidence": {
                "static_pressure": "high",
                "airflow": "low",
                "vibration": "high",
            },
        },
    )
    assert sess_res.status_code == 201, sess_res.text
    sess = sess_res.json()
    assert "NOT empirically calibrated real-world failure probabilities" in sess["calibration_disclaimer"]
    assert len(sess["conflicting_evidence_notes"]) >= 1
    assert len(sess["updates"]) == 1

    # Add technician filter inspection finding -> should boost filter_restriction substantially
    upd_res = client.post(
        f"/api/v1/bayesian/sessions/{sess['id']}/update",
        headers=tech_headers,
        json={
            "evidence_source": "technician_finding",
            "evidence_items": {"tech_filter_inspection": "dirty_clogged"},
        },
    )
    assert upd_res.status_code == 200, upd_res.text
    updated = upd_res.json()
    assert len(updated["updates"]) == 2
    assert updated["current_posteriors"]["filter_restriction"] > sess["current_posteriors"]["filter_restriction"]
    step2 = updated["updates"][1]
    assert any(ex["hypothesis"] == "filter_restriction" and ex["trend"] == "increased" for ex in step2["hypothesis_explanations"])
