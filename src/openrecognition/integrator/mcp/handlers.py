"""MCP tool and resource handlers (HTTP bridge to OpenRecognition API)."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any

from openrecognition.integrator.mcp.client import OpenRecognitionApiError, OpenRecognitionClient
from openrecognition.setup_status import SAFE_SETTINGS_KEYS, safe_settings_view, slim_models_status

Handler = Callable[[OpenRecognitionClient], Awaitable[str]]

WYOMING_PATCH_KEYS = frozenset(
    {
        "enabled",
        "uri",
        "upstream_uri",
        "home_assistant_url",
        "min_confidence",
        "require_speaker_match",
        "block_on_gate_reject",
        "tag_speaker",
        "include_confidence",
        "include_candidates",
        "include_sound_events",
        "zeroconf_enabled",
        "zeroconf_name",
        "advertise_host",
    }
)
MQTT_PATCH_KEYS = frozenset(
    {
        "enabled",
        "host",
        "port",
        "topic_prefix",
        "username",
        "password",
        "client_id",
        "use_tls",
        "tls_insecure",
        "qos",
        "retain",
    }
)
def _json_text(data: Any) -> str:
    return json.dumps(data, indent=2)


def _api_error_message(exc: OpenRecognitionApiError) -> str:
    if exc.detail:
        return f"{exc.message}\n{json.dumps(exc.detail, indent=2)}"
    return exc.message


def _drop_none(values: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in values.items() if value is not None}


def _allowed_patch(body: dict[str, Any], allowed: frozenset[str]) -> dict[str, Any] | str:
    unknown = sorted(key for key in body if key not in allowed)
    if unknown:
        return "Unsupported fields: " + ", ".join(unknown)
    cleaned = _drop_none(body)
    if not cleaned:
        return "Provide at least one field to change."
    return cleaned


async def _wrap(client: OpenRecognitionClient, coro: Awaitable[Any]) -> str:
    try:
        return _json_text(await coro)
    except OpenRecognitionApiError as exc:
        return _api_error_message(exc)
    except FileNotFoundError as exc:
        return str(exc)


async def get_setup(client: OpenRecognitionClient) -> str:
    return await _wrap(client, client.get_json("/v1/setup"))


async def recommend_setup(client: OpenRecognitionClient) -> str:
    try:
        data = await client.get_json("/v1/setup")
    except OpenRecognitionApiError as exc:
        return _api_error_message(exc)
    if not isinstance(data, dict):
        return _json_text(data)
    return _json_text(
        {
            "ready": data.get("ready"),
            "next_steps": data.get("next_steps"),
            "checklist": data.get("checklist"),
            "recommendations": data.get("recommendations"),
        }
    )


async def get_access(client: OpenRecognitionClient) -> str:
    return await _wrap(client, client.get_json("/v1/auth/me"))


async def get_health(client: OpenRecognitionClient) -> str:
    return await _wrap(client, client.get_json("/health"))


async def get_capabilities(client: OpenRecognitionClient) -> str:
    await client.ensure_ready()
    return await _wrap(client, client.get_json("/v1/capabilities"))


async def get_overview(client: OpenRecognitionClient) -> str:
    return await _wrap(client, client.get_json("/v1/console/overview"))


async def list_enrollments(
    client: OpenRecognitionClient,
    type: str | None = None,
    q: str | None = None,
) -> str:
    return await _wrap(
        client,
        client.get_json("/v1/enrollments", params=_drop_none({"type": type, "q": q})),
    )


async def get_enrollment(client: OpenRecognitionClient, enrollment_id: str) -> str:
    return await _wrap(client, client.get_json(f"/v1/enrollments/{enrollment_id}"))


async def list_samples(client: OpenRecognitionClient, enrollment_id: str) -> str:
    return await _wrap(client, client.get_json(f"/v1/enrollments/{enrollment_id}/samples"))


async def evaluate_enrollment(client: OpenRecognitionClient, enrollment_id: str) -> str:
    return await _wrap(client, client.post_json(f"/v1/enrollments/{enrollment_id}/evaluate", {}))


async def get_presence(client: OpenRecognitionClient) -> str:
    return await _wrap(client, client.get_json("/v1/presence"))


async def list_activity(
    client: OpenRecognitionClient,
    limit: int = 20,
    offset: int = 0,
    modality: str | None = None,
    label: str | None = None,
    entity_id: str | None = None,
) -> str:
    params = _drop_none(
        {
            "limit": limit,
            "offset": offset,
            "modality": modality,
            "label": label,
            "entity_id": entity_id,
        }
    )
    return await _wrap(client, client.get_json("/v1/admin/logs", params=params))


async def get_integrations(client: OpenRecognitionClient) -> str:
    return await _wrap(client, client.get_json("/v1/integrations"))


async def discover_integrations(client: OpenRecognitionClient, timeout: float = 3.0) -> str:
    return await _wrap(
        client,
        client.get_json("/v1/integrations/discover", params={"timeout": timeout}),
    )


async def test_wyoming_upstream(client: OpenRecognitionClient, uri: str | None = None) -> str:
    try:
        if not uri:
            wyoming = await client.get_json("/v1/integrations/wyoming")
            uri = wyoming.get("upstream_uri") if isinstance(wyoming, dict) else None
        if not uri:
            return "No upstream speech-to-text URI is set."
        return await _wrap(
            client,
            client.post_json("/v1/integrations/wyoming/test-upstream", {"uri": uri}),
        )
    except OpenRecognitionApiError as exc:
        return _api_error_message(exc)


async def test_home_assistant(client: OpenRecognitionClient, url: str | None = None) -> str:
    try:
        if not url:
            wyoming = await client.get_json("/v1/integrations/wyoming")
            url = wyoming.get("home_assistant_url") if isinstance(wyoming, dict) else None
        if not url:
            return "No Home Assistant URL is set."
        return await _wrap(
            client,
            client.post_json("/v1/integrations/wyoming/test-home-assistant", {"url": url}),
        )
    except OpenRecognitionApiError as exc:
        return _api_error_message(exc)


async def audio_gate(client: OpenRecognitionClient, file_path: str) -> str:
    await client.ensure_ready()
    return await _wrap(client, client.post_file("/v1/audio/gate", file_path))


async def recognize_audio(
    client: OpenRecognitionClient,
    file_path: str,
    mode: str = "full",
    dry_run: bool = False,
    min_confidence: float | None = None,
) -> str:
    await client.ensure_ready()
    if mode == "gate":
        return await _wrap(client, client.post_file("/v1/audio/gate", file_path))
    params: dict[str, str | float | bool] = {"mode": mode, "dry_run": dry_run}
    if min_confidence is not None:
        params["min_confidence"] = min_confidence
    return await _wrap(
        client,
        client.post_file("/v1/recognize/audio", file_path, params=params),
    )


async def recognize_image(
    client: OpenRecognitionClient,
    file_path: str,
    dry_run: bool = False,
    min_confidence: float | None = None,
    camera_id: str | None = None,
    zone: str | None = None,
) -> str:
    await client.ensure_ready()
    params: dict[str, str | float | bool] = {"dry_run": dry_run}
    if min_confidence is not None:
        params["min_confidence"] = min_confidence
    if camera_id:
        params["camera_id"] = camera_id
    if zone:
        params["zone"] = zone
    return await _wrap(
        client,
        client.post_file("/v1/recognize/image", file_path, params=params),
    )


async def recognize_image_url(
    client: OpenRecognitionClient,
    url: str,
    dry_run: bool = False,
    min_confidence: float | None = None,
) -> str:
    await client.ensure_ready()
    body: dict[str, Any] = {"url": url}
    params: dict[str, Any] = {"dry_run": dry_run}
    if min_confidence is not None:
        params["min_confidence"] = min_confidence
        body["match_policy"] = {"min_confidence": min_confidence}
    return await _wrap(
        client,
        client.post_json("/v1/recognize/image/url", body, params=params),
    )


async def recognize_video(
    client: OpenRecognitionClient,
    file_path: str,
    dry_run: bool = False,
    min_confidence: float | None = None,
    video_modalities: str | None = None,
) -> str:
    await client.ensure_ready()
    params: dict[str, str | float | bool] = {"dry_run": dry_run}
    if min_confidence is not None:
        params["min_confidence"] = min_confidence
    if video_modalities:
        params["video_modalities"] = video_modalities
    return await _wrap(
        client,
        client.post_file("/v1/recognize/video", file_path, params=params),
    )


async def enroll_from_paths(
    client: OpenRecognitionClient,
    enrollment_type: str,
    label: str,
    file_paths: list[str],
    species_hint: str | None = None,
) -> str:
    await client.ensure_ready()
    return await _wrap(
        client,
        client.post_files_enroll(
            enrollment_type=enrollment_type,
            label=label,
            file_paths=file_paths,
            species_hint=species_hint,
        ),
    )


async def add_samples(
    client: OpenRecognitionClient,
    enrollment_id: str,
    file_paths: list[str],
) -> str:
    await client.ensure_ready()
    return await _wrap(client, client.post_files_samples(enrollment_id, file_paths))


async def add_sample_from_url(
    client: OpenRecognitionClient,
    enrollment_id: str,
    url: str,
) -> str:
    await client.ensure_ready()
    return await _wrap(
        client,
        client.post_json(f"/v1/enrollments/{enrollment_id}/samples/url", {"url": url}),
    )


async def update_enrollment(
    client: OpenRecognitionClient,
    enrollment_id: str,
    label: str | None = None,
    threshold: float | None = None,
    enabled: bool | None = None,
    learn_enabled: bool | None = None,
    wyoming_min_confidence: float | None = None,
) -> str:
    body = _drop_none(
        {
            "label": label,
            "threshold": threshold,
            "enabled": enabled,
            "learn_enabled": learn_enabled,
            "wyoming_min_confidence": wyoming_min_confidence,
        }
    )
    if not body:
        return "Provide at least one field to change."
    return await _wrap(client, client.patch_json(f"/v1/enrollments/{enrollment_id}", body))


async def delete_sample(
    client: OpenRecognitionClient,
    enrollment_id: str,
    sample_id: str,
) -> str:
    return await _wrap(
        client,
        client.delete(f"/v1/enrollments/{enrollment_id}/samples/{sample_id}"),
    )


async def delete_enrollment(
    client: OpenRecognitionClient,
    enrollment_id: str,
    purge_media: bool = False,
) -> str:
    return await _wrap(
        client,
        client.delete(
            f"/v1/enrollments/{enrollment_id}",
            params={"purge_media": purge_media},
        ),
    )


async def get_settings(client: OpenRecognitionClient) -> str:
    try:
        data = await client.get_json("/v1/admin/settings")
    except OpenRecognitionApiError as exc:
        return _api_error_message(exc)
    if not isinstance(data, dict):
        return _json_text(data)
    return _json_text(safe_settings_view(data))


async def update_settings(client: OpenRecognitionClient, settings: dict[str, Any]) -> str:
    cleaned = _allowed_patch(settings, SAFE_SETTINGS_KEYS)
    if isinstance(cleaned, str):
        return cleaned
    return await _wrap(client, client.patch_json("/v1/admin/settings", cleaned))


async def get_models(client: OpenRecognitionClient) -> str:
    try:
        data = await client.get_json("/v1/admin/models")
    except OpenRecognitionApiError as exc:
        return _api_error_message(exc)
    if not isinstance(data, dict):
        return _json_text(data)
    return _json_text(slim_models_status(data))


async def download_models(
    client: OpenRecognitionClient,
    keys: list[str] | None = None,
    force: bool = False,
) -> str:
    body: dict[str, Any] = {"force": force}
    if keys:
        body["keys"] = keys
    return await _wrap(
        client,
        client.post_json("/v1/admin/models/download", body, timeout=600.0),
    )


async def set_active_model(client: OpenRecognitionClient, category: str, key: str) -> str:
    return await _wrap(
        client,
        client.post_json("/v1/admin/models/active", {"category": category, "key": key}),
    )


async def set_hardware_tier(client: OpenRecognitionClient, tier: str | None = None) -> str:
    try:
        data = await client.put_json("/v1/admin/models/hardware", {"tier": tier})
    except OpenRecognitionApiError as exc:
        return _api_error_message(exc)
    if not isinstance(data, dict):
        return _json_text(data)
    return _json_text(slim_models_status(data))


async def update_wyoming(client: OpenRecognitionClient, settings: dict[str, Any]) -> str:
    cleaned = _allowed_patch(settings, WYOMING_PATCH_KEYS)
    if isinstance(cleaned, str):
        return cleaned
    return await _wrap(client, client.patch_json("/v1/integrations/wyoming", cleaned))


async def update_mqtt(client: OpenRecognitionClient, settings: dict[str, Any]) -> str:
    cleaned = _allowed_patch(settings, MQTT_PATCH_KEYS)
    if isinstance(cleaned, str):
        return cleaned
    return await _wrap(client, client.patch_json("/v1/integrations/mqtt", cleaned))


async def test_mqtt(
    client: OpenRecognitionClient,
    host: str | None = None,
    port: int | None = None,
    username: str | None = None,
    password: str | None = None,
) -> str:
    try:
        mqtt = await client.get_json("/v1/integrations/mqtt")
        if not isinstance(mqtt, dict):
            return _json_text(mqtt)
        body = {
            "host": host or mqtt.get("host"),
            "port": port if port is not None else mqtt.get("port") or 1883,
            "username": username if username is not None else mqtt.get("username") or "",
            "client_id": mqtt.get("client_id") or "openrecognition",
            "use_tls": bool(mqtt.get("use_tls")),
            "tls_insecure": bool(mqtt.get("tls_insecure")),
        }
        if password is not None:
            body["password"] = password
        if not body["host"]:
            return "No MQTT host is set."
        return await _wrap(client, client.post_json("/v1/integrations/mqtt/test", body))
    except OpenRecognitionApiError as exc:
        return _api_error_message(exc)


async def create_webhook(
    client: OpenRecognitionClient,
    url: str,
    name: str = "",
    events: list[str] | None = None,
) -> str:
    body: dict[str, Any] = {"url": url, "name": name}
    if events:
        body["events"] = events
    return await _wrap(client, client.post_json("/v1/integrations/webhooks", body))


async def delete_webhook(client: OpenRecognitionClient, subscription_id: str) -> str:
    return await _wrap(client, client.delete(f"/v1/integrations/webhooks/{subscription_id}"))


async def resource_setup(client: OpenRecognitionClient) -> str:
    return await get_setup(client)


async def resource_health(client: OpenRecognitionClient) -> str:
    return await get_health(client)


async def resource_capabilities(client: OpenRecognitionClient) -> str:
    return await get_capabilities(client)


async def resource_overview(client: OpenRecognitionClient) -> str:
    return await get_overview(client)


async def resource_enrollments(client: OpenRecognitionClient) -> str:
    return await list_enrollments(client)


async def resource_integrations(client: OpenRecognitionClient) -> str:
    return await get_integrations(client)
