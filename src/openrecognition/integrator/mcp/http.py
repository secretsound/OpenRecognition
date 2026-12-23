"""Streamable HTTP MCP endpoint with API-key and OAuth bearer tokens."""

from __future__ import annotations

import json
import time
from typing import Any

import httpx
from starlette.requests import Request

from openrecognition.api.integrations_mcp import public_api_base_url
from openrecognition.app_state import AppState
from openrecognition.integrator.mcp.build import build_mcp_server
from openrecognition.integrator.mcp.client import OpenRecognitionClient
from openrecognition.integrator.mcp.server import mcp_available

IN_PROCESS_API_URL = "http://openrecognition"


class RequestScopedClient:
    """MCP tool client that forwards the current HTTP caller's bearer token."""

    def __init__(
        self,
        base_url: str,
        fallback_key: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.base_url = base_url
        self.fallback_key = fallback_key
        self.transport = transport

    def _inner(self) -> OpenRecognitionClient:
        token = self.fallback_key
        from mcp.server.auth.middleware.auth_context import get_access_token

        access = get_access_token()
        if access and access.token:
            token = access.token
        return OpenRecognitionClient(self.base_url, token, transport=self.transport)

    async def get_json(self, path: str, *, params: dict | None = None) -> dict | list:
        return await self._inner().get_json(path, params=params)

    async def post_json(
        self,
        path: str,
        body: dict,
        *,
        params: dict | None = None,
        timeout: float | None = None,
    ) -> dict | list:
        return await self._inner().post_json(path, body, params=params, timeout=timeout)

    async def patch_json(self, path: str, body: dict) -> dict | list:
        return await self._inner().patch_json(path, body)

    async def put_json(self, path: str, body: dict) -> dict | list:
        return await self._inner().put_json(path, body)

    async def delete(self, path: str, *, params: dict | None = None) -> dict | list:
        return await self._inner().delete(path, params=params)

    async def post_file(
        self,
        path: str,
        file_path: str,
        *,
        field_name: str = "file",
        params: dict | None = None,
    ) -> dict | list:
        return await self._inner().post_file(
            path, file_path, field_name=field_name, params=params
        )

    async def post_files_enroll(self, **kwargs: Any) -> dict:
        return await self._inner().post_files_enroll(**kwargs)

    async def post_files_samples(self, enrollment_id: str, file_paths: list[str]) -> dict:
        return await self._inner().post_files_samples(enrollment_id, file_paths)

    async def ensure_ready(self) -> None:
        await self._inner().ensure_ready()


class CombinedTokenVerifier:
    def __init__(self, state: AppState, resource_url: str):
        self.state = state
        self.resource_url = resource_url

    async def verify_token(self, token: str) -> Any:
        from datetime import datetime

        from mcp.server.auth.provider import AccessToken

        oauth = self.state.oauth.load_token(token, "access")
        if oauth:
            user = self.state.sessions.get_user(oauth["user_id"])
            if not user:
                return None
            try:
                expires = int(datetime.fromisoformat(oauth["expires_at"]).timestamp())
            except ValueError:
                expires = int(time.time()) + 60
            return AccessToken(
                token=token,
                client_id=oauth["client_id"],
                scopes=list(oauth["scopes"]),
                expires_at=expires,
                resource=self.resource_url,
                subject=user["username"],
            )
        key = self.state.api_keys.authenticate(token)
        if not key:
            return None
        return AccessToken(
            token=token,
            client_id=str(key.get("id") or key.get("name") or "api-key"),
            scopes=list(key.get("scopes") or []),
            resource=self.resource_url,
            subject=str(key.get("name") or "api-key"),
        )


class ApiKeyHeaderMiddleware:
    """Accept X-API-Key as a Bearer token for MCP HTTP clients."""

    def __init__(self, app: Any):
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope.get("type") == "http":
            headers = list(scope.get("headers") or [])
            has_auth = any(key.lower() == b"authorization" for key, _ in headers)
            api_key = next((value for key, value in headers if key.lower() == b"x-api-key"), None)
            if api_key and not has_auth:
                headers.append((b"authorization", b"Bearer " + api_key))
                scope = {**scope, "headers": headers}
        await self.app(scope, receive, send)


class ChallengeRewriteMiddleware:
    """Point OAuth discovery at the address the caller actually used."""

    def __init__(self, app: Any, state: AppState):
        self.app = app
        self.state = state

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive)
        metadata_url = (
            f"{public_api_base_url(self.state, request)}"
            "/.well-known/oauth-protected-resource/mcp"
        )

        async def send_wrapper(message: dict) -> None:
            if message.get("type") == "http.response.start" and message.get("status") == 401:
                headers = []
                for key, value in message.get("headers") or []:
                    if key.lower() == b"www-authenticate":
                        text = value.decode("latin1")
                        if "resource_metadata=" in text:
                            start = text.find('resource_metadata="')
                            if start >= 0:
                                start += len('resource_metadata="')
                                end = text.find('"', start)
                                if end > start:
                                    text = text[:start] + metadata_url + text[end:]
                        elif text.lower().startswith("bearer"):
                            text = f'{text}, resource_metadata="{metadata_url}"'
                        value = text.encode("latin1")
                    headers.append((key, value))
                if not any(key.lower() == b"www-authenticate" for key, _ in headers):
                    headers.append(
                        (
                            b"www-authenticate",
                            f'Bearer resource_metadata="{metadata_url}"'.encode("latin1"),
                        )
                    )
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_wrapper)


def build_http_mcp(state: AppState, asgi_app: Any) -> tuple[Any, Any] | None:
    """Return (ASGI app, session manager) for the Streamable HTTP MCP endpoint."""
    if not mcp_available():
        return None
    from pydantic import AnyHttpUrl

    from mcp.server.auth.settings import AuthSettings
    from mcp.server.transport_security import TransportSecuritySettings

    base = public_api_base_url(state)
    resource = f"{base}/mcp"
    transport = httpx.ASGITransport(app=asgi_app)
    client = RequestScopedClient(IN_PROCESS_API_URL, transport=transport)
    instructions = (
        "OpenRecognition recognition server. Start with get_setup or recommend_setup "
        "to see what is configured and what to do next. Tools follow the signed-in "
        "account or API key. File-path tools read files on this server."
    )
    server_kwargs: dict[str, Any] = {
        "client": client,
        "instructions": instructions,
    }
    if state.settings.auth_required:
        server_kwargs["token_verifier"] = CombinedTokenVerifier(state, resource)
        server_kwargs["auth"] = AuthSettings(
            issuer_url=AnyHttpUrl(base),
            resource_server_url=AnyHttpUrl(resource),
            required_scopes=[],
            validate_token_resource=False,
        )
    mcp = build_mcp_server(["admin"], **server_kwargs)
    starlette_app = mcp.streamable_http_app(
        streamable_http_path="/mcp",
        json_response=True,
        stateless_http=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        host="0.0.0.0",
    )
    wrapped = ChallengeRewriteMiddleware(ApiKeyHeaderMiddleware(starlette_app), state)
    manager = mcp.session_manager
    return wrapped, manager


def is_mcp_http_path(path: str) -> bool:
    if path != "/mcp" and not path.startswith("/mcp/"):
        return False
    return "/.well-known/" not in path


class McpHttpMiddleware:
    """Send /mcp traffic to the Streamable HTTP MCP app."""

    def __init__(self, app: Any):
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope.get("type") == "http" and is_mcp_http_path(scope.get("path") or ""):
            mcp_app = getattr(getattr(scope.get("app"), "state", None), "mcp_http", None)
            if mcp_app is None:
                body = json.dumps(
                    {
                        "error": "mcp_unavailable",
                        "error_description": "MCP HTTP support is not available on this server",
                    }
                ).encode()
                await send(
                    {
                        "type": "http.response.start",
                        "status": 503,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode()),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": body})
                return
            await mcp_app(scope, receive, send)
            return
        await self.app(scope, receive, send)
