"""OpenRecognition Home Assistant integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.components import webhook
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    HomeAssistantError,
)
from homeassistant.helpers import config_validation as cv

from .api_client import (
    OpenRecognitionAuthError,
    OpenRecognitionClient,
    OpenRecognitionError,
)
from .assist import async_setup_assist
from .const import (
    CONF_API_KEY,
    CONF_MIN_CONFIDENCE,
    CONF_POLL_INTERVAL,
    CONF_REGISTER_WEBHOOK,
    CONF_TIMEOUT,
    CONF_URL,
    CONF_VERIFY_SSL,
    CONF_WEBHOOK_DEBOUNCE,
    CONF_WEBHOOK_SUBSCRIPTION_ID,
    DEFAULT_MIN_CONFIDENCE,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_TIMEOUT,
    DOMAIN,
    PLATFORMS,
    SERVICE_AUDIO_GATE,
    SERVICE_RECOGNIZE_AUDIO,
    SERVICE_RECOGNIZE_IMAGE,
    SERVICE_RECOGNIZE_VIDEO,
    SERVICE_RELOAD,
    SERVICES,
)
from .coordinator import OpenRecognitionCoordinator
from .wyoming_listen import async_start_wyoming_speaker_bridge, async_stop_wyoming_speaker_bridge

_LOGGER = logging.getLogger(__name__)

SERVICE_SCHEMA_AUDIO = vol.Schema(
    {
        vol.Required("file_path"): cv.string,
        vol.Optional("mode", default="identify"): vol.In(["gate", "identify", "full"]),
        vol.Optional("min_confidence"): vol.All(vol.Coerce(float), vol.Range(0, 1)),
        vol.Optional("camera_id"): cv.string,
        vol.Optional("zone"): cv.string,
    }
)

SERVICE_SCHEMA_IMAGE = vol.Schema(
    {
        vol.Optional("file_path"): cv.string,
        vol.Optional("image_url"): cv.string,
        vol.Optional("min_confidence"): vol.All(vol.Coerce(float), vol.Range(0, 1)),
        vol.Optional("camera_id"): cv.string,
        vol.Optional("zone"): cv.string,
    }
)

SERVICE_SCHEMA_VIDEO = vol.Schema(
    {
        vol.Required("file_path"): cv.string,
        vol.Optional("min_confidence"): vol.All(vol.Coerce(float), vol.Range(0, 1)),
        vol.Optional("camera_id"): cv.string,
        vol.Optional("zone"): cv.string,
    }
)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up the integration (yaml not supported)."""
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up OpenRecognition from a config entry."""
    client = OpenRecognitionClient(
        entry.data[CONF_URL],
        entry.data[CONF_API_KEY],
        verify_ssl=entry.data.get(CONF_VERIFY_SSL, True),
        timeout=entry.data.get(CONF_TIMEOUT, DEFAULT_TIMEOUT),
    )

    poll = entry.options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)
    coordinator = OpenRecognitionCoordinator(hass, client, entry.entry_id, poll)

    try:
        await coordinator.async_config_entry_first_refresh()
    except ConfigEntryAuthFailed:
        raise
    except OpenRecognitionAuthError as exc:
        raise ConfigEntryAuthFailed(str(exc)) from exc
    except Exception as exc:
        raise ConfigEntryNotReady(str(exc)) from exc

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {
        "coordinator": coordinator,
        "client": client,
        "config_entry": entry,
    }

    webhook_id = entry.data.get("webhook_id")
    if not webhook_id:
        webhook_id = webhook.async_generate_id()
        hass.config_entries.async_update_entry(
            entry,
            data={**entry.data, "webhook_id": webhook_id},
        )

    async def handle_webhook(hass: HomeAssistant, webhook_id: str, request) -> None:
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001 — webhook body may not be JSON
            _LOGGER.warning("OpenRecognition webhook: invalid JSON")
            return
        coordinator.apply_recognition_payload(body)
        event_entity = hass.data[DOMAIN][entry.entry_id].get("recognition_event")
        if event_entity:
            event_entity.fire_recognition(body)

    webhook.async_register(
        hass,
        DOMAIN,
        "OpenRecognition",
        webhook_id,
        handle_webhook,
        allowed_methods=["POST"],
    )

    if entry.data.get(CONF_REGISTER_WEBHOOK):
        await _register_remote_webhook(hass, entry, client, webhook_id, coordinator)
    else:
        coordinator.webhook_registered = False
        coordinator.webhook_error = None

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    async_start_wyoming_speaker_bridge(hass, entry.entry_id)
    if not hass.services.has_service(DOMAIN, SERVICE_RECOGNIZE_AUDIO):
        _async_register_services(hass)
    await async_setup_assist(hass, entry.entry_id)

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


def _webhook_issue_id(entry_id: str) -> str:
    return f"webhook_register_{entry_id}"


def _set_webhook_issue(hass: HomeAssistant, entry: ConfigEntry, error: str | None) -> None:
    try:
        from homeassistant.helpers import issue_registry as ir
    except ImportError:
        return
    issue_id = _webhook_issue_id(entry.entry_id)
    if error:
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="webhook_register_failed",
            translation_placeholders={"error": error},
        )
        return
    ir.async_delete_issue(hass, DOMAIN, issue_id)


async def _register_remote_webhook(
    hass: HomeAssistant,
    entry: ConfigEntry,
    client: OpenRecognitionClient,
    webhook_id: str,
    coordinator: OpenRecognitionCoordinator,
) -> None:
    """Tell OpenRecognition to POST matches to our HA webhook."""
    url = webhook.async_generate_url(hass, webhook_id)
    debounce = entry.options.get(CONF_WEBHOOK_DEBOUNCE, 30)
    sub_id = entry.data.get(CONF_WEBHOOK_SUBSCRIPTION_ID)
    if sub_id:
        try:
            await client.delete_webhook(sub_id)
        except OpenRecognitionError:
            pass
    try:
        sub = await client.create_webhook(url, debounce_seconds=debounce)
        hass.config_entries.async_update_entry(
            entry,
            data={**entry.data, CONF_WEBHOOK_SUBSCRIPTION_ID: sub["id"]},
        )
        coordinator.webhook_registered = True
        coordinator.webhook_error = None
        _set_webhook_issue(hass, entry, None)
    except OpenRecognitionError as exc:
        coordinator.webhook_registered = False
        coordinator.webhook_error = str(exc)
        _LOGGER.warning("Could not register OpenRecognition webhook: %s", exc)
        _set_webhook_issue(hass, entry, str(exc))


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    webhook_id = entry.data.get("webhook_id")
    if webhook_id:
        webhook.async_unregister(hass, webhook_id)

    sub_id = entry.data.get(CONF_WEBHOOK_SUBSCRIPTION_ID)
    if sub_id:
        client: OpenRecognitionClient | None = (
            hass.data.get(DOMAIN, {}).get(entry.entry_id, {}).get("client")
        )
        if client:
            try:
                await client.delete_webhook(sub_id)
            except OpenRecognitionError:
                pass

    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    _set_webhook_issue(hass, entry, None)
    domain_data = hass.data.get(DOMAIN, {})
    domain_data.pop(entry.entry_id, None)
    async_stop_wyoming_speaker_bridge(entry.entry_id)
    if not domain_data:
        for service in SERVICES:
            if hass.services.has_service(DOMAIN, service):
                hass.services.async_remove(DOMAIN, service)
    return unload_ok


def _runtime(hass: HomeAssistant) -> dict[str, Any]:
    """Return the runtime for the service call.

    Services are global. One OpenRecognition server is the expected setup; with more
    than one config entry the earliest entry handles the call.
    """
    entries = hass.data.get(DOMAIN) or {}
    if not entries:
        raise HomeAssistantError("OpenRecognition is not loaded")
    runtime = next(iter(entries.values()))
    if len(entries) > 1:
        _LOGGER.warning(
            "Multiple OpenRecognition entries; services use %s",
            runtime["config_entry"].data.get(CONF_URL),
        )
    return runtime


def _recognition_response(result: dict[str, Any] | None, event: str) -> dict[str, Any]:
    payload = dict(result or {})
    payload["event"] = event
    payload.setdefault("entities", [])
    return payload


def _async_register_services(hass: HomeAssistant) -> None:
    """Register integration services once. Handlers resolve the loaded entry at call time."""

    async def recognize_audio(call: ServiceCall) -> dict[str, Any]:
        runtime = _runtime(hass)
        entry: ConfigEntry = runtime["config_entry"]
        client: OpenRecognitionClient = runtime["client"]
        coordinator: OpenRecognitionCoordinator = runtime["coordinator"]
        audio, name, _ = await hass.async_add_executor_job(
            OpenRecognitionClient.read_file, call.data["file_path"]
        )
        min_c = call.data.get("min_confidence") or entry.options.get(
            CONF_MIN_CONFIDENCE, DEFAULT_MIN_CONFIDENCE
        )
        result = await client.recognize_audio(
            audio,
            mode=call.data.get("mode", "identify"),
            min_confidence=min_c,
            camera_id=call.data.get("camera_id"),
            zone=call.data.get("zone"),
            filename=name,
        )
        payload = _recognition_response(result, "service.recognize_audio")
        coordinator.apply_recognition_payload(payload)
        return payload

    async def recognize_image(call: ServiceCall) -> dict[str, Any]:
        runtime = _runtime(hass)
        entry: ConfigEntry = runtime["config_entry"]
        client: OpenRecognitionClient = runtime["client"]
        coordinator: OpenRecognitionCoordinator = runtime["coordinator"]
        min_c = call.data.get("min_confidence") or entry.options.get(
            CONF_MIN_CONFIDENCE, DEFAULT_MIN_CONFIDENCE
        )
        if call.data.get("image_url"):
            result = await client.recognize_image_url(
                call.data["image_url"],
                min_confidence=min_c,
                camera_id=call.data.get("camera_id"),
                zone=call.data.get("zone"),
            )
        elif call.data.get("file_path"):
            image, name, ctype = await hass.async_add_executor_job(
                OpenRecognitionClient.read_file, call.data["file_path"]
            )
            result = await client.recognize_image(
                image,
                min_confidence=min_c,
                camera_id=call.data.get("camera_id"),
                zone=call.data.get("zone"),
                content_type=ctype,
                filename=name,
            )
        else:
            raise HomeAssistantError("Provide file_path or image_url")
        payload = _recognition_response(result, "service.recognize_image")
        coordinator.apply_recognition_payload(payload)
        return payload

    async def recognize_video(call: ServiceCall) -> dict[str, Any]:
        runtime = _runtime(hass)
        entry: ConfigEntry = runtime["config_entry"]
        client: OpenRecognitionClient = runtime["client"]
        coordinator: OpenRecognitionCoordinator = runtime["coordinator"]
        video, name, ctype = await hass.async_add_executor_job(
            OpenRecognitionClient.read_file, call.data["file_path"]
        )
        min_c = call.data.get("min_confidence") or entry.options.get(
            CONF_MIN_CONFIDENCE, DEFAULT_MIN_CONFIDENCE
        )
        result = await client.recognize_video(
            video,
            min_confidence=min_c,
            camera_id=call.data.get("camera_id"),
            zone=call.data.get("zone"),
            filename=name,
            content_type=ctype,
        )
        payload = _recognition_response(result, "service.recognize_video")
        coordinator.apply_recognition_payload(payload)
        return payload

    async def audio_gate(call: ServiceCall) -> dict[str, Any]:
        runtime = _runtime(hass)
        client: OpenRecognitionClient = runtime["client"]
        coordinator: OpenRecognitionCoordinator = runtime["coordinator"]
        audio, name, _ = await hass.async_add_executor_job(
            OpenRecognitionClient.read_file, call.data["file_path"]
        )
        result = await client.audio_gate(audio, filename=name)
        payload = _recognition_response(result, "service.audio_gate")
        coordinator.apply_recognition_payload(payload)
        return payload

    async def reload_catalog(_call: ServiceCall) -> dict[str, Any]:
        runtime = _runtime(hass)
        coordinator: OpenRecognitionCoordinator = runtime["coordinator"]
        await coordinator.async_request_refresh()
        return {
            "enrollments": len(coordinator.data.enrollments),
            "presence": len(coordinator.data.presence),
        }

    hass.services.async_register(
        DOMAIN,
        SERVICE_RECOGNIZE_AUDIO,
        recognize_audio,
        schema=SERVICE_SCHEMA_AUDIO,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RECOGNIZE_IMAGE,
        recognize_image,
        schema=SERVICE_SCHEMA_IMAGE,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RECOGNIZE_VIDEO,
        recognize_video,
        schema=SERVICE_SCHEMA_VIDEO,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_AUDIO_GATE,
        audio_gate,
        schema=vol.Schema({vol.Required("file_path"): cv.string}),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RELOAD,
        reload_catalog,
        supports_response=SupportsResponse.OPTIONAL,
    )
