"""Data update coordinator for enrollments and presence."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api_client import (
    OpenRecognitionAuthError,
    OpenRecognitionClient,
    OpenRecognitionError,
)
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
        self.webhook_error: str | None = None
        self.webhook_registered = False

    async def _async_update_data(self) -> CoordinatorData:
        try:
            enrollments = await self.client.list_enrollments()
            presence = await self.client.get_presence()
        except OpenRecognitionAuthError as exc:
            from homeassistant.exceptions import ConfigEntryAuthFailed

            raise ConfigEntryAuthFailed(str(exc)) from exc
        except OpenRecognitionError as exc:
            raise UpdateFailed(str(exc)) from exc

        last_match = self.data.last_match if self.data else LastMatch()
        last_speaker = self.data.last_speaker if self.data else LastMatch()
        if last_match.label is None and presence:
            newest = max(presence, key=lambda row: str(row.get("last_seen_at") or ""))
            last_match = LastMatch(
                label=newest.get("label"),
                enrollment_id=newest.get("enrollment_id"),
                confidence=newest.get("confidence"),
                modality=newest.get("last_modality"),
                event="presence",
            )
            if last_speaker.label is None and newest.get("last_modality") == "audio":
                last_speaker = last_match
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
            known = [
                item
                for item in entities
                if item.get("entity_id") and item.get("label") not in (None, "", "unknown")
            ]
            top = max(known, key=lambda item: float(item.get("confidence") or 0.0)) if known else entities[0]
            match.label = top.get("label")
            match.enrollment_id = top.get("entity_id")
            match.confidence = top.get("confidence")
            match.modality = top.get("modality")
            match.recognition_type = top.get("recognition_type")

        soundish = match.recognition_type in ("sound", "sound_event") or match.label in (
            None,
            "",
            "unknown",
        )
        speakerish = not soundish and (
            match.modality in ("audio", "video")
            or (
                match.recognition_type
                and (
                    "speaker" in str(match.recognition_type)
                    or match.recognition_type == "person"
                )
            )
        )
        if self.data:
            self.data.last_match = match
            if speakerish:
                self.data.last_speaker = match
        else:
            self.data = CoordinatorData(
                last_match=match,
                last_speaker=match if speakerish else LastMatch(),
            )

        self.async_set_updated_data(self.data)
