"""GET /v1/setup snapshot for operators and MCP clients."""


def test_setup_requires_read(client):
    r = client.get("/v1/setup")
    assert r.status_code == 401


def test_setup_snapshot_shape(client, auth_headers):
    r = client.get("/v1/setup", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert isinstance(body["ready"], bool)
    assert body["hardware"]["effective"] in ("pi", "mini", "desktop", "server")
    assert isinstance(body["checklist"], list)
    assert isinstance(body["recommendations"], list)
    assert isinstance(body["next_steps"], list)
    assert "library" in body
    assert "integrations" in body
    assert "models" in body
    mqtt = body["integrations"]["mqtt"]
    assert "password" not in mqtt
    assert "password_set" in mqtt
    ids = {item["id"] for item in body["checklist"]}
    assert {"models", "library", "wyoming", "mqtt"} <= ids
    assert "/v1/setup" in client.get("/v1/capabilities", headers=auth_headers).json()["endpoints"]


def test_setup_recommends_first_enrollment_when_library_empty(client, auth_headers):
    body = client.get("/v1/setup", headers=auth_headers).json()
    if body["library"]["enrollment_count"] != 0:
        return
    tools = {item.get("mcp_tool") for item in body["recommendations"]}
    assert "enroll_from_paths" in tools


def test_read_key_can_view_setup(client, auth_headers):
    created = client.post(
        "/v1/auth/keys",
        headers=auth_headers,
        json={"name": "setup-read", "scopes": ["read"]},
    )
    assert created.status_code == 200
    key = created.json()["key"]
    r = client.get("/v1/setup", headers={"Authorization": f"Bearer {key}"})
    assert r.status_code == 200
    assert "recommendations" in r.json()
