from app.services import gemini_service


def test_gemini_status_never_exposes_api_key(client, tech_headers):
    res = client.get("/api/v1/gemini/status", headers=tech_headers)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["sdk"] == "@google/genai"
    assert "api_key" not in str(data).lower()
    assert "aq.ab8rn" not in str(data).lower()


def test_gemini_sanitization_and_output_validation():
    raw = {
        "equipment": {"asset_id": "AHU-01", "email": "secret@corp.ai", "api_key": "SECRET_KEY"},
        "nested": [{"password": "123", "value": 42.5}],
    }
    clean = gemini_service.sanitize_context(raw)
    assert "email" not in clean["equipment"]
    assert "api_key" not in clean["equipment"]
    assert "password" not in clean["nested"][0]
    assert clean["nested"][0]["value"] == 42.5

    ok_bad, err_bad = gemini_service._validate_ai_output("copilot", {"foo": "bar"})
    assert ok_bad is False
    assert "missing" in (err_bad or "").lower()

    ok_good, err_good = gemini_service._validate_ai_output(
        "copilot",
        {"problem_summary": "Verified telemetry.", "confidence_or_limitations": "Bounded to DB."},
    )
    assert ok_good is True
    assert err_good is None


def test_gemini_analyze_endpoint_handles_fallback_gracefully(client, tech_headers):
    res = client.post(
        "/api/v1/gemini/analyze",
        headers=tech_headers,
        json={"task": "what_if", "extra_context": {"lowest_cost_scenario": "Replace Filter"}},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["task"] == "what_if"
    assert "grounding_notice" in body
    assert body["fallback_used"] is True
