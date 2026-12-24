"""OAuth 2.1 authorization server for MCP clients such as Bifrost."""

from __future__ import annotations

import html
from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from openrecognition.api.deps import get_state
from openrecognition.api.integrations_mcp import public_api_base_url
from openrecognition.app_state import AppState
from openrecognition.auth.oauth_store import ALLOWED_SCOPES, normalize_scopes

router = APIRouter(tags=["oauth"])


def _base(state: AppState, request: Request) -> str:
    return public_api_base_url(state, request)


def _issuer_metadata(state: AppState, request: Request) -> dict[str, Any]:
    base = _base(state, request)
    return {
        "issuer": base,
        "authorization_endpoint": f"{base}/authorize",
        "token_endpoint": f"{base}/token",
        "registration_endpoint": f"{base}/register",
        "revocation_endpoint": f"{base}/revoke",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": [
            "none",
            "client_secret_post",
            "client_secret_basic",
        ],
        "scopes_supported": list(ALLOWED_SCOPES),
        "client_id_metadata_document_supported": True,
        "authorization_response_iss_parameter_supported": True,
    }


def _resource_metadata(state: AppState, request: Request) -> dict[str, Any]:
    base = _base(state, request)
    return {
        "resource": f"{base}/mcp",
        "authorization_servers": [base],
        "bearer_methods_supported": ["header"],
        "scopes_supported": list(ALLOWED_SCOPES),
    }


def _cors_headers() -> dict[str, str]:
    return {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        "Access-Control-Allow-Headers": "Authorization, Content-Type, MCP-Protocol-Version",
        "Cache-Control": "no-store",
        "Pragma": "no-cache",
    }


def _oauth_error(error: str, description: str, status: int = 400) -> JSONResponse:
    return JSONResponse(
        {"error": error, "error_description": description},
        status_code=status,
        headers=_cors_headers(),
    )


def _redirect_with(uri: str, params: dict[str, str | None]) -> RedirectResponse:
    query = urlencode({key: value for key, value in params.items() if value is not None})
    join = "&" if "?" in uri else "?"
    return RedirectResponse(f"{uri}{join}{query}", status_code=302)


def _client_secret(request: Request, form: dict[str, str]) -> tuple[str | None, str | None]:
    client_id = form.get("client_id")
    secret = form.get("client_secret")
    header = request.headers.get("authorization") or ""
    if header.lower().startswith("basic "):
        import base64

        try:
            decoded = base64.b64decode(header[6:]).decode()
        except (ValueError, UnicodeDecodeError):
            return client_id, secret
        if ":" in decoded:
            basic_id, basic_secret = decoded.split(":", 1)
            client_id = client_id or basic_id
            secret = secret or basic_secret
    return client_id, secret


_SCOPE_HELP = {
    "read": "View the library, activity, and setup",
    "recognize": "Run recognition",
    "enroll": "Create profiles and add samples",
    "update": "Change existing profiles",
    "delete": "Remove profiles and samples",
    "admin": "Full access, including models and settings",
}


def _scope_list_html(scopes: list[str] | None) -> str:
    wanted = [scope for scope in (scopes or []) if scope in _SCOPE_HELP]
    if not wanted:
        wanted = list(ALLOWED_SCOPES)
    items = "".join(
        f"<li><strong>{html.escape(scope)}</strong> — {html.escape(_SCOPE_HELP[scope])}</li>"
        for scope in wanted
    )
    return f"<p>This connection is asking for:</p><ul>{items}</ul>"


def _login_page(
    *,
    ticket: str,
    client_name: str,
    username: str | None,
    sso_enabled: bool,
    sso_label: str,
    scopes: list[str] | None = None,
    error: str | None = None,
) -> HTMLResponse:
    safe_ticket = html.escape(ticket, quote=True)
    safe_client = html.escape(client_name or "this assistant")
    error_html = f"<p class='err'>{html.escape(error)}</p>" if error else ""
    scopes_html = _scope_list_html(scopes)
    if username:
        body = f"""
        <p>Allow <strong>{safe_client}</strong> to use OpenRecognition as
        <strong>{html.escape(username)}</strong>?</p>
        {scopes_html}
        <form method="post" action="/oauth/login">
          <input type="hidden" name="ticket" value="{safe_ticket}">
          <button type="submit" name="approve" value="1">Allow access</button>
        </form>
        """
    else:
        sso = ""
        if sso_enabled:
            nxt = html.escape(f"/oauth/login?ticket={ticket}", quote=True)
            sso = (
                f"<p><a href='/v1/auth/sso/start?next={nxt}'>"
                f"Sign in with {html.escape(sso_label)}</a></p>"
            )
        body = f"""
        <p>Sign in with your OpenRecognition account to let
        <strong>{safe_client}</strong> connect.</p>
        {scopes_html}
        {error_html}
        <form method="post" action="/oauth/login">
          <input type="hidden" name="ticket" value="{safe_ticket}">
          <label>Username or email <input name="username" autocomplete="username" required></label>
          <label>Password
            <input name="password" type="password" autocomplete="current-password" required>
          </label>
          <button type="submit" name="approve" value="1">Sign in and allow</button>
        </form>
        {sso}
        """
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Sign in to OpenRecognition</title>
<style>
body {{ font-family: sans-serif; max-width: 28rem; margin: 3rem auto; color: #1b1b1b; }}
label {{ display: block; margin: 0.8rem 0; }}
input {{ display: block; width: 100%; margin-top: 0.3rem; padding: 0.4rem; }}
button {{ margin-top: 1rem; padding: 0.5rem 0.9rem; }}
.err {{ color: #a40000; }}
</style></head><body>
<h1>OpenRecognition</h1>
{body}
</body></html>"""
    return HTMLResponse(page)


@router.options("/.well-known/oauth-authorization-server")
@router.options("/.well-known/oauth-authorization-server/mcp")
@router.options("/.well-known/openid-configuration")
@router.options("/.well-known/openid-configuration/mcp")
@router.options("/.well-known/oauth-protected-resource")
@router.options("/.well-known/oauth-protected-resource/mcp")
@router.options("/register")
@router.options("/token")
@router.options("/revoke")
def oauth_cors_preflight():
    return JSONResponse({}, headers=_cors_headers())


@router.get("/.well-known/oauth-authorization-server")
@router.get("/.well-known/oauth-authorization-server/mcp")
@router.get("/.well-known/openid-configuration")
@router.get("/.well-known/openid-configuration/mcp")
@router.get("/mcp/.well-known/oauth-authorization-server")
@router.get("/mcp/.well-known/openid-configuration")
def authorization_server_metadata(request: Request, state: AppState = Depends(get_state)):
    return JSONResponse(_issuer_metadata(state, request), headers=_cors_headers())


@router.get("/.well-known/oauth-protected-resource")
@router.get("/.well-known/oauth-protected-resource/mcp")
@router.get("/mcp/.well-known/oauth-protected-resource")
def protected_resource_metadata(request: Request, state: AppState = Depends(get_state)):
    return JSONResponse(_resource_metadata(state, request), headers=_cors_headers())


@router.post("/register")
async def register_client(request: Request, state: AppState = Depends(get_state)):
    try:
        body = await request.json()
    except ValueError:
        return _oauth_error("invalid_client_metadata", "JSON body required")
    if not isinstance(body, dict):
        return _oauth_error("invalid_client_metadata", "JSON object required")
    redirect_uris = body.get("redirect_uris") or []
    if not isinstance(redirect_uris, list) or not redirect_uris:
        return _oauth_error("invalid_redirect_uri", "redirect_uris is required")
    try:
        created = state.oauth.register_client(
            redirect_uris=[str(uri) for uri in redirect_uris],
            client_name=str(body.get("client_name") or ""),
            token_endpoint_auth_method=str(body.get("token_endpoint_auth_method") or "none"),
            grant_types=body.get("grant_types"),
            response_types=body.get("response_types"),
            scope=str(body.get("scope") or ""),
        )
    except ValueError as exc:
        return _oauth_error("invalid_client_metadata", str(exc))
    payload = {
        "client_id": created["client_id"],
        "client_name": created["client_name"],
        "redirect_uris": created["redirect_uris"],
        "grant_types": created["grant_types"],
        "response_types": created["response_types"],
        "token_endpoint_auth_method": created["token_endpoint_auth_method"],
        "scope": created["scope"],
    }
    if created.get("client_secret"):
        payload["client_secret"] = created["client_secret"]
    return JSONResponse(payload, status_code=201, headers=_cors_headers())


@router.get("/authorize")
def authorize(
    request: Request,
    app_state: AppState = Depends(get_state),
    response_type: str = "",
    client_id: str = "",
    redirect_uri: str = "",
    scope: str = "",
    code_challenge: str = "",
    code_challenge_method: str = "",
    resource: str | None = None,
):
    oauth_state = request.query_params.get("state")
    state = app_state
    client = state.oauth.ensure_client(client_id)
    if not client:
        return _oauth_error("invalid_client", "Unknown client", 401)
    if redirect_uri not in client["redirect_uris"]:
        return _oauth_error("invalid_request", "redirect_uri is not registered")
    if response_type != "code":
        return _redirect_with(
            redirect_uri, {"error": "unsupported_response_type", "state": oauth_state}
        )
    if code_challenge_method != "S256" or not code_challenge:
        return _redirect_with(
            redirect_uri,
            {
                "error": "invalid_request",
                "error_description": "PKCE S256 is required",
                "state": oauth_state,
            },
        )
    requested = [part for part in scope.split() if part]
    ticket = state.oauth.create_pending(
        client_id=client_id,
        redirect_uri=redirect_uri,
        state=oauth_state,
        scopes=requested,
        code_challenge=code_challenge,
        resource=resource,
    )
    return RedirectResponse(f"/oauth/login?ticket={ticket}", status_code=302)


@router.get("/oauth/login")
def oauth_login_form(request: Request, ticket: str = "", state: AppState = Depends(get_state)):
    pending = state.oauth.get_pending(ticket)
    if not pending:
        return HTMLResponse(
            "This sign-in link has expired. Start the connection again.", status_code=400
        )
    client = state.oauth.get_client(pending["client_id"]) or {}
    cookie = request.cookies.get("or_session")
    session = state.sessions.get_session(cookie) if cookie else None
    return _login_page(
        ticket=ticket,
        client_name=str(client.get("client_name") or "this assistant"),
        username=session["username"] if session else None,
        sso_enabled=bool(state.settings.sso_enabled),
        sso_label=state.settings.sso_label or "Single sign-on",
        scopes=list(pending.get("scopes") or []),
    )


@router.post("/oauth/login")
def oauth_login_submit(
    request: Request,
    state: AppState = Depends(get_state),
    ticket: str = Form(""),
    username: str = Form(""),
    password: str = Form(""),
    approve: str = Form(""),
):
    pending = state.oauth.get_pending(ticket)
    if not pending:
        return HTMLResponse(
            "This sign-in link has expired. Start the connection again.", status_code=400
        )
    client = state.oauth.get_client(pending["client_id"]) or {}
    client_host = request.client.host if request.client else "unknown"
    cookie = request.cookies.get("or_session")
    session = state.sessions.get_session(cookie) if cookie else None
    user_id = session["user_id"] if session else None
    username_out = session["username"] if session else None
    if not user_id:
        if not state.login_limiter.allow(client_host, state.settings.auth_rate_limit_per_minute):
            return _login_page(
                ticket=ticket,
                client_name=str(client.get("client_name") or "this assistant"),
                username=None,
                sso_enabled=bool(state.settings.sso_enabled),
                sso_label=state.settings.sso_label or "Single sign-on",
                scopes=list(pending.get("scopes") or []),
                error="Too many sign-in attempts. Wait a minute and try again.",
            )
        user = state.sessions.authenticate_user(username, password)
        if not user:
            return _login_page(
                ticket=ticket,
                client_name=str(client.get("client_name") or "this assistant"),
                username=None,
                sso_enabled=bool(state.settings.sso_enabled),
                sso_label=state.settings.sso_label or "Single sign-on",
                scopes=list(pending.get("scopes") or []),
                error="Those credentials did not match.",
            )
        user_id = user["id"]
        username_out = user["username"]
    if approve != "1":
        return _login_page(
            ticket=ticket,
            client_name=str(client.get("client_name") or "this assistant"),
            username=username_out,
            sso_enabled=bool(state.settings.sso_enabled),
            sso_label=state.settings.sso_label or "Single sign-on",
            scopes=list(pending.get("scopes") or []),
        )
    user = state.sessions.get_user(user_id)
    if not user:
        return HTMLResponse("That account is no longer available.", status_code=400)
    allowed = state.groups.scopes_for_user(user["id"], user["role"])
    scopes = normalize_scopes(pending["scopes"], allowed)
    issued = state.oauth.issue_code(ticket, user_id, scopes)
    if not issued:
        return HTMLResponse(
            "This sign-in link has expired. Start the connection again.", status_code=400
        )
    response = _redirect_with(
        issued["redirect_uri"],
        {
            "code": issued["code"],
            "state": issued.get("state"),
            "iss": public_api_base_url(state, request),
        },
    )
    if not session:
        sid = state.sessions.create_session(user_id)
        response.set_cookie(
            key="or_session",
            value=sid,
            httponly=True,
            samesite="lax",
            secure=request.url.scheme == "https",
            path="/",
            max_age=state.settings.session_ttl_minutes * 60,
        )
    return response


@router.post("/token")
async def token(request: Request, state: AppState = Depends(get_state)):
    form = {key: str(value) for key, value in (await request.form()).items()}
    grant = form.get("grant_type") or ""
    client_id, secret = _client_secret(request, form)
    if not client_id:
        return _oauth_error("invalid_client", "client_id is required", 401)
    state.oauth.ensure_client(client_id)
    client = state.oauth.authenticate_client(client_id, secret)
    if not client:
        return _oauth_error("invalid_client", "Client authentication failed", 401)
    if grant == "authorization_code":
        consumed = state.oauth.consume_code(
            code=form.get("code") or "",
            client_id=client_id,
            redirect_uri=form.get("redirect_uri"),
            code_verifier=form.get("code_verifier") or "",
        )
        if not consumed:
            return _oauth_error("invalid_grant", "Authorization code is invalid")
        tokens = state.oauth.issue_tokens(
            client_id=client_id,
            user_id=consumed["user_id"],
            scopes=consumed["scopes"],
            resource=consumed.get("resource") or form.get("resource"),
        )
        return JSONResponse(tokens, headers=_cors_headers())
    if grant == "refresh_token":
        current = state.oauth.rotate_refresh(form.get("refresh_token") or "", client_id)
        if not current:
            return _oauth_error("invalid_grant", "Refresh token is invalid")
        tokens = state.oauth.issue_tokens(
            client_id=client_id,
            user_id=current["user_id"],
            scopes=current["scopes"],
            resource=current.get("resource") or form.get("resource"),
        )
        return JSONResponse(tokens, headers=_cors_headers())
    return _oauth_error("unsupported_grant_type", "Use authorization_code or refresh_token")


@router.post("/revoke")
async def revoke(request: Request, state: AppState = Depends(get_state)):
    form = {key: str(value) for key, value in (await request.form()).items()}
    raw = form.get("token") or ""
    if raw:
        state.oauth.revoke(raw)
    return JSONResponse({"ok": True}, headers=_cors_headers())
