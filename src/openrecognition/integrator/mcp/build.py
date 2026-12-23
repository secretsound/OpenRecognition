"""Build a scope-filtered MCP server instance."""

from __future__ import annotations

import inspect
from collections.abc import Callable
from typing import Any

from openrecognition.integrator.mcp import handlers
from openrecognition.integrator.mcp.catalog import MCP_RESOURCES, MCP_TOOLS
from openrecognition.integrator.mcp.client import OpenRecognitionClient
from openrecognition.integrator.mcp.scopes import (
    resolve_mcp_resources,
    resolve_mcp_tools,
)
from openrecognition.integrator.mcp.server import mcp_server_class


def _bind_client(fn: Callable[..., Any], client: Any) -> Callable[..., Any]:
    """Wrap a handler so the MCP tool only receives user-visible parameters."""

    sig = inspect.signature(fn)
    params = [p for p in sig.parameters.values() if p.name != "client"]

    async def wrapper(*args: Any, **kwargs: Any) -> str:
        bound = sig.bind(client, *args, **kwargs)
        bound.apply_defaults()
        return await fn(*bound.args, **bound.kwargs)

    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    wrapper.__signature__ = sig.replace(parameters=params)  # type: ignore[attr-defined]
    return wrapper


def build_mcp_server(
    granted_scopes: list[str],
    tool_allowlist: list[str] | None = None,
    *,
    client: Any | None = None,
    instructions: str | None = None,
    token_verifier: Any | None = None,
    auth: Any | None = None,
):
    server_cls = mcp_server_class()
    if server_cls is None:
        raise RuntimeError("MCP package not installed")

    client = client or OpenRecognitionClient.from_env()
    tool_metas = resolve_mcp_tools(granted_scopes, tool_allowlist)
    allowed_tools = {t["name"] for t in tool_metas}
    allowed_resources = {r["uri"] for r in resolve_mcp_resources(tool_metas)}

    kwargs: dict[str, Any] = {
        "instructions": instructions
        or (
            "OpenRecognition recognition server. Start with get_setup or recommend_setup "
            "to see what is configured and what to do next. Tools call the local REST API; "
            "only tools allowed by this API key are listed. File-path tools read files on "
            "the machine running this MCP process. Keep openrecognition serve running."
        ),
    }
    if auth is not None:
        kwargs["auth"] = auth
        kwargs["token_verifier"] = token_verifier
    mcp = server_cls("openrecognition", **kwargs)

    tool_map: dict[str, Callable[..., Any]] = {
        name: getattr(handlers, name) for name in (meta["name"] for meta in MCP_TOOLS)
    }

    for meta in MCP_TOOLS:
        name = meta["name"]
        if name not in allowed_tools:
            continue
        fn = tool_map[name]
        mcp.add_tool(
            _bind_client(fn, client),
            name=name,
            description=meta["description"],
        )

    resource_map: dict[str, Callable[..., Any]] = {
        "openrecognition://setup": handlers.resource_setup,
        "openrecognition://health": handlers.resource_health,
        "openrecognition://capabilities": handlers.resource_capabilities,
        "openrecognition://overview": handlers.resource_overview,
        "openrecognition://enrollments": handlers.resource_enrollments,
        "openrecognition://integrations": handlers.resource_integrations,
    }

    for meta in MCP_RESOURCES:
        uri = meta["uri"]
        if uri not in allowed_resources:
            continue
        fn = resource_map[uri]
        mcp.resource(uri, name=meta["name"], description=meta["description"])(
            _bind_client(fn, client)
        )

    if not allowed_tools and not allowed_resources:

        async def _no_access() -> str:
            return (
                "This API key has no MCP tool scopes. Grant read, recognize, enroll, "
                "update, delete, and/or admin on the key used in OPENRECOGNITION_API_KEY."
            )

        mcp.add_tool(
            _no_access,
            name="scope_required",
            description="Placeholder when the API key has no MCP scopes.",
        )

    return mcp
