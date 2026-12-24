"""Base entity for OpenRecognition."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import OpenRecognitionCoordinator


class OpenRecognitionEntity(CoordinatorEntity[OpenRecognitionCoordinator]):
    """Base coordinator-backed entity."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: OpenRecognitionCoordinator, entry_id: str) -> None:
        super().__init__(coordinator)
        self._entry_id = entry_id

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._entry_id)},
            name="OpenRecognition",
            manufacturer=MANUFACTURER,
            model="Recognition service",
        )
