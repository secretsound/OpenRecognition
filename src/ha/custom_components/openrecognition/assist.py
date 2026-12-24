"""Assist pipeline hooks for primary speaker identification."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import start

from .api_client import OpenRecognitionError
from .const import CONF_IDENTIFY_ON_UTTERANCE, DOMAIN, EVENT_SPEAKER_IDENTIFIED
from .coordinator import OpenRecognitionCoordinator

_LOGGER = logging.getLogger(__name__)

# Assist pipeline event names vary by HA version; we listen to several.
_ASSIST_EVENTS = (
    "assist_pipeline_run",
    "assist_pipeline_finished",
)

_AUDIO_KEYS = ("stt_output", "audio_input", "audio")


def _audio_bytes(data: dict[str, Any]) -> bytes | None:
    """Return inline audio bytes from pipeline event data when present."""
    for key in _AUDIO_KEYS:
        block = data.get(key)
        if isinstance(block, dict) and isinstance(block.get("data"), (bytes, bytearray)):
            return bytes(block["data"])
        if isinstance(block, (bytes, bytearray)):
            return bytes(block)
    return None


def _audio_path(data: dict[str, Any]) -> str | None:
    """Return a filesystem path from pipeline event data when present."""
    for key in _AUDIO_KEYS:
        block = data.get(key)
        if not isinstance(block, dict):
            continue
        path = block.get("path") or block.get("file")
        if isinstance(path, str) and path:
            return path
    return None


async def async_setup_assist(hass: HomeAssistant, entry_id: str) -> None:
    """Register Assist pipeline listeners when enabled."""
    entry_data = hass.data[DOMAIN].get(entry_id)
    if not entry_data:
        return
    entry = entry_data.get("config_entry")
    if not entry or not entry.options.get(CONF_IDENTIFY_ON_UTTERANCE, False):
        return

    coordinator: OpenRecognitionCoordinator = entry_data["coordinator"]
    client = entry_data["client"]
    min_conf = entry.options.get("min_confidence", 0.75)
    unsubs: list[Callable[[], None]] = []

    async def _process_assist(data: dict) -> None:
        audio = _audio_bytes(data)
        if audio is None:
            path = _audio_path(data)
            if not path:
                return
            try:
                audio = await hass.async_add_executor_job(Path(path).read_bytes)
            except OSError:
                return
        if not audio:
            return
        try:
            gate = await client.audio_gate(audio)
            if gate.get("gate") != "accept":
                payload = {"gate": gate.get("gate"), "entities": [], "event": "assist.gate_reject"}
                coordinator.apply_recognition_payload(payload)
                return
            result = await client.recognize_audio(
                audio,
                mode="identify",
                min_confidence=min_conf,
            )
            result["event"] = EVENT_SPEAKER_IDENTIFIED
            coordinator.apply_recognition_payload(result)
            hass.bus.async_fire(
                EVENT_SPEAKER_IDENTIFIED,
                {
                    "label": coordinator.data.last_speaker.label,
                    "enrollment_id": coordinator.data.last_speaker.enrollment_id,
                    "confidence": coordinator.data.last_speaker.confidence,
                    "entry_id": entry_id,
                },
            )
        except OpenRecognitionError as exc:
            _LOGGER.debug("Assist speaker identify skipped: %s", exc)

    @callback
    def _on_assist_event(event) -> None:
        data = event.data if hasattr(event, "data") else {}
        hass.async_create_task(_process_assist(data))

    @callback
    def _register(_hass: HomeAssistant) -> None:
        for name in _ASSIST_EVENTS:
            unsubs.append(hass.bus.async_listen(name, _on_assist_event))

    cancel_start = start.async_at_start(hass, _register)

    @callback
    def _unsubscribe() -> None:
        cancel_start()
        while unsubs:
            unsubs.pop()()

    entry.async_on_unload(_unsubscribe)
