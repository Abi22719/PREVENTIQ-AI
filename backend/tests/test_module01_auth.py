def test_register_login_profile_and_logout_revocation(client):
    # Weak password rejected
    bad_reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "weak@test.ai",
            "full_name": "Weak User",
            "password": "short",
            "role_name": "Technician",
        },
    )
    assert bad_reg.status_code == 422

    # Valid registration
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "newtech@test.ai",
            "full_name": "New Tech",
            "password": "StrongPass1!",
            "role_name": "Technician",
            "department": "Field Ops",
        },
    )
    assert reg.status_code == 201, reg.text
    assert reg.json()["role"]["name"] == "Technician"

    # Invalid login safely rejected
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "newtech@test.ai", "password": "WrongPassword9"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["detail"] == "Invalid email or password."

    # Valid login
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "newtech@test.ai", "password": "StrongPass1!"},
    )
    assert login_res.status_code == 200
    tokens = login_res.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    # Profile retrieval & update
    me_res = client.get("/api/v1/auth/me", headers=headers)
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "newtech@test.ai"

    upd_res = client.put(
        "/api/v1/auth/me",
        headers=headers,
        json={"full_name": "New Tech Updated", "phone": "+1-555-9000"},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["full_name"] == "New Tech Updated"

    # Logout revokes current JWT
    logout_res = client.post("/api/v1/auth/logout", headers=headers)
    assert logout_res.status_code == 200

    revoked_me = client.get("/api/v1/auth/me", headers=headers)
    assert revoked_me.status_code == 401


def test_password_reset_and_rbac_and_account_status(client, admin_headers, tech_headers):
    # Technician cannot access Admin user list
    forbidden = client.get("/api/v1/users", headers=tech_headers)
    assert forbidden.status_code == 403

    # Admin lists users
    users_res = client.get("/api/v1/users", headers=admin_headers)
    assert users_res.status_code == 200
    users = users_res.json()
    target = next(u for u in users if u["email"] == "newtech@test.ai")

    # Admin suspends user -> login blocked
    susp = client.patch(
        f"/api/v1/users/{target['id']}",
        headers=admin_headers,
        json={"account_status": "suspended"},
    )
    assert susp.status_code == 200
    blocked_login = client.post(
        "/api/v1/auth/login",
        json={"email": "newtech@test.ai", "password": "StrongPass1!"},
    )
    assert blocked_login.status_code == 403

    # Reactivate
    client.patch(
        f"/api/v1/users/{target['id']}",
        headers=admin_headers,
        json={"account_status": "active"},
    )

    # Password reset request + confirm
    req_reset = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "newtech@test.ai"},
    )
    assert req_reset.status_code == 200
    reset_token = req_reset.json()["reset_token_preview"]
    assert reset_token

    conf = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": reset_token, "new_password": "ResetPass2!"},
    )
    assert conf.status_code == 200

    # Token cannot be reused
    reuse = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": reset_token, "new_password": "AnotherPass3!"},
    )
    assert reuse.status_code == 400

    # Login with new password succeeds
    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": "newtech@test.ai", "password": "ResetPass2!"},
    )
    assert new_login.status_code == 200
