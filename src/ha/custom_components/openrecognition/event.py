"""Event platform for OpenRecognition recognition webhooks."""

from __future__ import annotations

from typing import ClassVar

from homeassistant.components.event import EventEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DOMAIN,
    EVENT_RECOGNITION_MATCH,
    EVENT_RECOGNITION_NO_MATCH,
    EVENT_RECOGNITION_UNKNOWN,
)
from .coordinator import OpenRecognitionCoordinator
from .entity import OpenRecognitionEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: OpenRecognitionCoordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    entity = RecognitionEventEntity(coordinator, entry)
    async_add_entities([entity])
    hass.data[DOMAIN][entry.entry_id]["recognition_event"] = entity


class RecognitionEventEntity(OpenRecognitionEntity, EventEntity):
    """Fires when OpenRecognition posts a recognition webhook."""

    _attr_name = "Recognition"
    _attr_event_types: ClassVar[list[str]] = [
        EVENT_RECOGNITION_MATCH,
        EVENT_RECOGNITION_UNKNOWN,
        EVENT_RECOGNITION_NO_MATCH,
    ]
    _attr_icon = "mdi:face-recognition"

    def __init__(self, coordinator: OpenRecognitionCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry.entry_id)
        self._attr_unique_id = f"{entry.entry_id}_recognition_event"

    @callback
    def fire_recognition(self, payload: dict) -> None:
        """Trigger event from webhook handler."""
        event_type = payload.get("event") or EVENT_RECOGNITION_MATCH
        self._trigger_event(event_type, payload)
