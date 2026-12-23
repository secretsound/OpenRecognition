"""OAuth clients, login tickets, codes, and tokens for MCP sign-in."""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlparse

from openrecognition.gallery.db import Database

ACCESS_TTL_SECONDS = 3600
REFRESH_TTL_SECONDS = 30 * 24 * 3600
CODE_TTL_SECONDS = 300
PENDING_TTL_SECONDS = 600
ALLOWED_SCOPES = ("read", "recognize", "enroll", "update", "delete", "admin")


def _now() -> datetime:
    return datetime.now(UTC)


def _now_iso() -> str:
    return _now().isoformat()


def hash_token(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def pkce_s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def normalize_scopes(requested: list[str] | None, allowed: list[str]) -> list[str]:
    have = [scope for scope in allowed if scope in ALLOWED_SCOPES or scope == "admin"]
    if "admin" in have:
        have = ["admin", "read", "recognize", "enroll", "update", "delete"]
    if not requested:
        return have
    wanted = [scope for scope in requested if scope in have]
    return wanted or have


def valid_redirect_uri(uri: str) -> bool:
    parsed = urlparse(uri)
    if parsed.scheme not in {"http", "https"}:
        return False
    return bool(parsed.netloc) and not parsed.fragment


class OAuthStore:
    def __init__(self, db: Database):
        self.db = db

    def register_client(
        self,
        *,
        redirect_uris: list[str],
        client_name: str = "",
        token_endpoint_auth_method: str = "none",
        grant_types: list[str] | None = None,
        response_types: list[str] | None = None,
        scope: str = "",
    ) -> dict[str, Any]:
        if not redirect_uris or any(not valid_redirect_uri(uri) for uri in redirect_uris):
            raise ValueError("Each redirect URI must be an http(s) URL")
        method = token_endpoint_auth_method or "none"
        if method not in {"none", "client_secret_post", "client_secret_basic"}:
            raise ValueError("Unsupported token endpoint auth method")
        client_id = secrets.token_urlsafe(24)
        secret = None if method == "none" else secrets.token_urlsafe(32)
        self.db.execute(
            """INSERT INTO oauth_clients (
                client_id, client_secret_hash, client_name, redirect_uris, grant_types,
                response_types, token_endpoint_auth_method, scope, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                client_id,
                hash_token(secret) if secret else None,
                (client_name or "MCP client")[:80],
                json.dumps(redirect_uris),
                json.dumps(grant_types or ["authorization_code", "refresh_token"]),
                json.dumps(response_types or ["code"]),
                method,
                scope or " ".join(ALLOWED_SCOPES),
                _now_iso(),
            ),
        )
        out = self.get_client(client_id)
        assert out is not None
        if secret:
            out["client_secret"] = secret
        return out

    def ensure_client(self, client_id: str) -> dict[str, Any] | None:
        """Return a registered client, or load a Client ID Metadata Document."""
        client = self.get_client(client_id)
        if client:
            return client
        metadata = fetch_client_metadata_document(client_id)
        if not metadata:
            return None
        return self.upsert_public_client(
            client_id=client_id,
            redirect_uris=metadata["redirect_uris"],
            client_name=str(metadata.get("client_name") or "MCP client"),
            token_endpoint_auth_method=str(
                metadata.get("token_endpoint_auth_method") or "none"
            ),
            grant_types=metadata.get("grant_types"),
            response_types=metadata.get("response_types"),
            scope=str(metadata.get("scope") or ""),
        )

    def upsert_public_client(
        self,
        *,
        client_id: str,
        redirect_uris: list[str],
        client_name: str = "",
        token_endpoint_auth_method: str = "none",
        grant_types: list[str] | None = None,
        response_types: list[str] | None = None,
        scope: str = "",
    ) -> dict[str, Any]:
        if not redirect_uris or any(not valid_redirect_uri(uri) for uri in redirect_uris):
            raise ValueError("Each redirect URI must be an http(s) URL")
        existing = self.get_client(client_id)
        payload = (
            (client_name or "MCP client")[:80],
            json.dumps(redirect_uris),
            json.dumps(grant_types or ["authorization_code", "refresh_token"]),
            json.dumps(response_types or ["code"]),
            token_endpoint_auth_method or "none",
            scope or " ".join(ALLOWED_SCOPES),
        )
        if existing:
            self.db.execute(
                """UPDATE oauth_clients SET client_name = ?, redirect_uris = ?, grant_types = ?,
                   response_types = ?, token_endpoint_auth_method = ?, scope = ?
                   WHERE client_id = ?""",
                (*payload, client_id),
            )
        else:
            self.db.execute(
                """INSERT INTO oauth_clients (
                    client_id, client_secret_hash, client_name, redirect_uris, grant_types,
                    response_types, token_endpoint_auth_method, scope, created_at
                ) VALUES (?, NULL, ?, ?, ?, ?, ?, ?, ?)""",
                (client_id, *payload, _now_iso()),
            )
        out = self.get_client(client_id)
        assert out is not None
        return out

    def get_client(self, client_id: str) -> dict[str, Any] | None:
        row = self.db.fetchone("SELECT * FROM oauth_clients WHERE client_id = ?", (client_id,))
        if not row:
            return None
        return {
            "client_id": row["client_id"],
            "client_secret_hash": row["client_secret_hash"],
            "client_name": row["client_name"],
            "redirect_uris": json.loads(row["redirect_uris"]),
            "grant_types": json.loads(row["grant_types"]),
            "response_types": json.loads(row["response_types"]),
            "token_endpoint_auth_method": row["token_endpoint_auth_method"],
            "scope": row["scope"],
        }

    def authenticate_client(self, client_id: str, client_secret: str | None) -> dict[str, Any] | None:
        client = self.get_client(client_id)
        if not client:
            return None
        method = client["token_endpoint_auth_method"]
        if method == "none":
            return client
        if not client_secret or not client["client_secret_hash"]:
            return None
        if hash_token(client_secret) != client["client_secret_hash"]:
            return None
        return client

    def create_pending(
        self,
        *,
        client_id: str,
        redirect_uri: str,
        state: str | None,
        scopes: list[str],
        code_challenge: str,
        resource: str | None,
    ) -> str:
        ticket = secrets.token_urlsafe(32)
        expires = (_now() + timedelta(seconds=PENDING_TTL_SECONDS)).isoformat()
        self.db.execute(
            """INSERT INTO oauth_pending (
                ticket, client_id, redirect_uri, state, scopes, code_challenge, resource, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                ticket,
                client_id,
                redirect_uri,
                state,
                json.dumps(scopes),
                code_challenge.rstrip("="),
                resource,
                expires,
            ),
        )
        return ticket

    def get_pending(self, ticket: str) -> dict[str, Any] | None:
        row = self.db.fetchone("SELECT * FROM oauth_pending WHERE ticket = ?", (ticket,))
        if not row:
            return None
        if datetime.fromisoformat(row["expires_at"]) < _now():
            self.db.execute("DELETE FROM oauth_pending WHERE ticket = ?", (ticket,))
            return None
        return {
            "ticket": row["ticket"],
            "client_id": row["client_id"],
            "redirect_uri": row["redirect_uri"],
            "state": row["state"],
            "scopes": json.loads(row["scopes"]),
            "code_challenge": row["code_challenge"],
            "resource": row["resource"],
        }

    def issue_code(self, ticket: str, user_id: str, scopes: list[str]) -> dict[str, Any] | None:
        pending = self.get_pending(ticket)
        if not pending:
            return None
        code = secrets.token_urlsafe(32)
        expires = (_now() + timedelta(seconds=CODE_TTL_SECONDS)).isoformat()
        self.db.execute(
            """INSERT INTO oauth_codes (
                code_hash, client_id, user_id, redirect_uri, scopes, code_challenge, resource, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                hash_token(code),
                pending["client_id"],
                user_id,
                pending["redirect_uri"],
                json.dumps(scopes),
                pending["code_challenge"],
                pending["resource"],
                expires,
            ),
        )
        self.db.execute("DELETE FROM oauth_pending WHERE ticket = ?", (ticket,))
        return {**pending, "code": code, "user_id": user_id, "scopes": scopes}

    def consume_code(
        self,
        *,
        code: str,
        client_id: str,
        redirect_uri: str | None,
        code_verifier: str,
    ) -> dict[str, Any] | None:
        row = self.db.fetchone(
            "SELECT * FROM oauth_codes WHERE code_hash = ?",
            (hash_token(code),),
        )
        if not row:
            return None
        self.db.execute("DELETE FROM oauth_codes WHERE code_hash = ?", (hash_token(code),))
        if row["client_id"] != client_id:
            return None
        if datetime.fromisoformat(row["expires_at"]) < _now():
            return None
        if redirect_uri and redirect_uri != row["redirect_uri"]:
            return None
        if pkce_s256(code_verifier) != str(row["code_challenge"]).rstrip("="):
            return None
        return {
            "client_id": row["client_id"],
            "user_id": row["user_id"],
            "redirect_uri": row["redirect_uri"],
            "scopes": json.loads(row["scopes"]),
            "resource": row["resource"],
        }

    def issue_tokens(
        self,
        *,
        client_id: str,
        user_id: str,
        scopes: list[str],
        resource: str | None,
    ) -> dict[str, Any]:
        access = secrets.token_urlsafe(32)
        refresh = secrets.token_urlsafe(32)
        now = _now()
        self.db.execute(
            """INSERT INTO oauth_tokens (
                token_hash, kind, client_id, user_id, scopes, resource, expires_at
            ) VALUES (?, 'access', ?, ?, ?, ?, ?)""",
            (
                hash_token(access),
                client_id,
                user_id,
                json.dumps(scopes),
                resource,
                (now + timedelta(seconds=ACCESS_TTL_SECONDS)).isoformat(),
            ),
        )
        self.db.execute(
            """INSERT INTO oauth_tokens (
                token_hash, kind, client_id, user_id, scopes, resource, expires_at
            ) VALUES (?, 'refresh', ?, ?, ?, ?, ?)""",
            (
                hash_token(refresh),
                client_id,
                user_id,
                json.dumps(scopes),
                resource,
                (now + timedelta(seconds=REFRESH_TTL_SECONDS)).isoformat(),
            ),
        )
        return {
            "access_token": access,
            "refresh_token": refresh,
            "token_type": "Bearer",
            "expires_in": ACCESS_TTL_SECONDS,
            "scope": " ".join(scopes),
        }

    def load_token(self, raw: str, kind: str) -> dict[str, Any] | None:
        row = self.db.fetchone(
            "SELECT * FROM oauth_tokens WHERE token_hash = ? AND kind = ?",
            (hash_token(raw), kind),
        )
        if not row:
            return None
        if datetime.fromisoformat(row["expires_at"]) < _now():
            self.db.execute("DELETE FROM oauth_tokens WHERE token_hash = ?", (row["token_hash"],))
            return None
        return {
            "token": raw,
            "client_id": row["client_id"],
            "user_id": row["user_id"],
            "scopes": json.loads(row["scopes"]),
            "resource": row["resource"],
            "expires_at": row["expires_at"],
        }

    def rotate_refresh(self, raw: str, client_id: str) -> dict[str, Any] | None:
        current = self.load_token(raw, "refresh")
        if not current or current["client_id"] != client_id:
            return None
        self.db.execute(
            "DELETE FROM oauth_tokens WHERE token_hash = ?",
            (hash_token(raw),),
        )
        return current

    def revoke(self, raw: str) -> None:
        self.db.execute("DELETE FROM oauth_tokens WHERE token_hash = ?", (hash_token(raw),))


def fetch_client_metadata_document(client_id: str) -> dict[str, Any] | None:
    """Load an HTTPS Client ID Metadata Document when client_id is its URL."""
    parsed = urlparse(client_id)
    if parsed.scheme != "https" or not parsed.netloc or parsed.fragment:
        return None
    try:
        import httpx

        response = httpx.get(
            client_id,
            timeout=5.0,
            follow_redirects=False,
            headers={"Accept": "application/json"},
        )
    except httpx.HTTPError:
        return None
    if response.status_code != 200 or len(response.content) > 65536:
        return None
    try:
        body = response.json()
    except ValueError:
        return None
    if not isinstance(body, dict):
        return None
    redirect_uris = body.get("redirect_uris") or []
    if not isinstance(redirect_uris, list) or not redirect_uris:
        return None
    uris = [str(uri) for uri in redirect_uris]
    if any(not valid_redirect_uri(uri) for uri in uris):
        return None
    document_id = str(body.get("client_id") or client_id)
    if document_id != client_id:
        return None
    return {
        "client_id": client_id,
        "client_name": str(body.get("client_name") or "MCP client"),
        "redirect_uris": uris,
        "grant_types": body.get("grant_types"),
        "response_types": body.get("response_types"),
        "token_endpoint_auth_method": str(body.get("token_endpoint_auth_method") or "none"),
        "scope": str(body.get("scope") or ""),
    }
