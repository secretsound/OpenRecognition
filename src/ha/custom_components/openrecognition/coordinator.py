"""Data update coordinator for enrollments and presence."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api_client import OpenRecognitionClient, OpenRecognitionError
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


@dataclass
class LastMatch:
    """Most recent recognition (webhook or service)."""

    label: str | None = None
    enrollment_id: str | None = None
    confidence: float | None = None
    modality: str | None = None
    recognition_type: str | None = None
    event: str | None = None
    gate: str | None = None
    reason: str | None = None
    accepted: bool | None = None
    transcript: str | None = None
    request_id: str | None = None
    updated_at: datetime | None = None


@dataclass
class CoordinatorData:
    """Coordinator snapshot."""

    enrollments: list[dict[str, Any]] = field(default_factory=list)
    presence: list[dict[str, Any]] = field(default_factory=list)
    last_match: LastMatch = field(default_factory=LastMatch)
    last_speaker: LastMatch = field(default_factory=LastMatch)


class OpenRecognitionCoordinator(DataUpdateCoordinator[CoordinatorData]):
    """Poll OpenRecognition for enrollments and presence."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: OpenRecognitionClient,
        entry_id: str,
        poll_interval: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=poll_interval),
        )
        self.client = client
        self.entry_id = entry_id
        self.data = CoordinatorData()

    async def _async_update_data(self) -> CoordinatorData:
        try:
            enrollments = await self.client.list_enrollments(etype="person")
            presence = await self.client.get_presence()
        except OpenRecognitionError as exc:
            raise UpdateFailed(str(exc)) from exc

        last_match = self.data.last_match if self.data else LastMatch()
        last_speaker = self.data.last_speaker if self.data else LastMatch()
        return CoordinatorData(
            enrollments=enrollments,
            presence=presence,
            last_match=last_match,
            last_speaker=last_speaker,
        )

    def apply_recognition_payload(self, payload: dict[str, Any]) -> None:
        """Update last_match from webhook or service response."""
        event = payload.get("event")
        entities = payload.get("entities") or []
        gate = payload.get("gate")
        meta = payload.get("meta") or {}
        request_id = meta.get("request_id")

        match = LastMatch(
            event=event,
            gate=gate,
            reason=payload.get("reason"),
            accepted=payload.get("accepted") if "accepted" in payload else None,
            transcript=payload.get("transcript"),
            request_id=request_id,
            updated_at=datetime.now(),
        )
        if entities:
            top = entities[0]
            match.label = top.get("label")
            match.enrollment_id = top.get("entity_id")
            match.confidence = top.get("confidence")
            match.modality = top.get("modality")
            match.recognition_type = top.get("recognition_type")

        if self.data:
            self.data.last_match = match
            if match.modality == "audio" or (
                match.recognition_type and "speaker" in str(match.recognition_type)
            ):
                self.data.last_speaker = match
        else:
            self.data = CoordinatorData(last_match=match, last_speaker=match)

        self.async_set_updated_data(self.data)
