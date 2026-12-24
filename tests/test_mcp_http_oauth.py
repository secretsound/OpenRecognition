"""HTTP MCP endpoint, header auth, and OAuth sign-in."""

from __future__ import annotations

import base64
import hashlib
import secrets
from urllib.parse import parse_qs, urlparse

MCP_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}


def _pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    return verifier, challenge


def _mcp(client, method: str, *, headers: dict | None = None, params: dict | None = None, req_id: int = 1):
    payload = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
    return client.post("/mcp", headers={**MCP_HEADERS, **(headers or {})}, json=payload)


def test_oauth_discovery_documents(client):
    issuer = client.get("/.well-known/oauth-authorization-server")
    assert issuer.status_code == 200
    body = issuer.json()
    assert body["issuer"]
    assert body["authorization_endpoint"].endswith("/authorize")
    assert body["token_endpoint"].endswith("/token")
    assert body["registration_endpoint"].endswith("/register")
    assert "S256" in body["code_challenge_methods_supported"]
    assert body["client_id_metadata_document_supported"] is True

    resource = client.get("/.well-known/oauth-protected-resource/mcp")
    assert resource.status_code == 200
    meta = resource.json()
    assert meta["resource"].endswith("/mcp")
    assert meta["authorization_servers"] == [body["issuer"]]


def test_mcp_http_requires_auth(client):
    response = client.get("/mcp")
    assert response.status_code == 401
    challenge = response.headers.get("www-authenticate", "")
    assert "resource_metadata=" in challenge
    assert "/.well-known/oauth-protected-resource/mcp" in challenge

    listed = _mcp(client, "tools/list")
    assert listed.status_code == 401


def test_mcp_http_accepts_api_key_header(client, auth_headers):
    init = _mcp(
        client,
        "initialize",
        headers=auth_headers,
        params={
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "0"},
        },
    )
    assert init.status_code == 200, init.text
    listed = _mcp(client, "tools/list", headers=auth_headers, req_id=2)
    assert listed.status_code == 200, listed.text
    names = {tool["name"] for tool in listed.json()["result"]["tools"]}
    assert "get_setup" in names
    assert "get_health" in names

    health = _mcp(
        client,
        "tools/call",
        headers=auth_headers,
        req_id=3,
        params={"name": "get_health", "arguments": {}},
    )
    assert health.status_code == 200, health.text
    text = health.json()["result"]["content"][0]["text"]
    assert "status" in text or "ok" in text.lower() or "ready" in text.lower()


def test_mcp_http_accepts_x_api_key(client, admin_key):
    listed = _mcp(client, "tools/list", headers={"X-API-Key": admin_key})
    assert listed.status_code == 200, listed.text
    names = {tool["name"] for tool in listed.json()["result"]["tools"]}
    assert "get_setup" in names


def test_oauth_login_issues_token_for_mcp_and_rest(client, admin_key):
    registered = client.post(
        "/register",
        json={
            "client_name": "Bifrost",
            "redirect_uris": ["http://bifrost.test/api/oauth/callback"],
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
        },
    )
    assert registered.status_code == 201, registered.text
    client_id = registered.json()["client_id"]
    verifier, challenge = _pkce()
    authorize = client.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": "http://bifrost.test/api/oauth/callback",
            "state": "abc",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "resource": "http://testserver/mcp",
        },
        follow_redirects=False,
    )
    assert authorize.status_code == 302
    login_url = authorize.headers["location"]
    ticket = parse_qs(urlparse(login_url).query)["ticket"][0]

    consent = client.get(f"/oauth/login?ticket={ticket}")
    assert consent.status_code == 200
    assert "asking for" in consent.text

    denied = client.post(
        "/oauth/login",
        data={"ticket": ticket, "username": "admin", "password": "wrong", "approve": "1"},
    )
    assert denied.status_code == 200
    assert "did not match" in denied.text
    assert "asking for" in denied.text

    approved = client.post(
        "/oauth/login",
        data={
            "ticket": ticket,
            "username": "admin",
            "password": "test-admin-password",
            "approve": "1",
        },
        follow_redirects=False,
    )
    assert approved.status_code == 302, approved.text
    redirected = urlparse(approved.headers["location"])
    query = parse_qs(redirected.query)
    assert query["state"] == ["abc"]
    code = query["code"][0]

    token = client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": "http://bifrost.test/api/oauth/callback",
            "client_id": client_id,
            "code_verifier": verifier,
        },
    )
    assert token.status_code == 200, token.text
    access = token.json()["access_token"]
    refresh = token.json()["refresh_token"]
    oauth_headers = {"Authorization": f"Bearer {access}"}

    me = client.get("/v1/auth/me", headers=oauth_headers)
    assert me.status_code == 200, me.text
    assert me.json()["credential_type"] == "oauth"
    assert me.json()["name"] == "admin"
    assert "admin" in me.json()["scopes"]

    listed = _mcp(client, "tools/list", headers=oauth_headers)
    assert listed.status_code == 200, listed.text
    setup = _mcp(
        client,
        "tools/call",
        headers=oauth_headers,
        req_id=4,
        params={"name": "get_setup", "arguments": {}},
    )
    assert setup.status_code == 200, setup.text
    assert setup.json()["result"]["content"][0]["text"]

    refreshed = client.post(
        "/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": refresh,
            "client_id": client_id,
        },
    )
    assert refreshed.status_code == 200, refreshed.text
    assert refreshed.json()["access_token"] != access

    # Shared API keys still work on REST after OAuth is enabled.
    rest = client.get("/v1/auth/me", headers={"Authorization": f"Bearer {admin_key}"})
    assert rest.status_code == 200
    assert rest.json()["credential_type"] == "api_key"
