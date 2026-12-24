"""Sensor platform for OpenRecognition."""

from __future__ import annotations

from datetime import UTC, datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    ATTR_ACCEPTED,
    ATTR_CONFIDENCE,
    ATTR_ENROLLMENT_ID,
    ATTR_EVENT,
    ATTR_GATE,
    ATTR_LABEL,
    ATTR_MODALITY,
    ATTR_PERSON_ENTITY_ID,
    ATTR_REASON,
    ATTR_RECOGNITION_TYPE,
    ATTR_REQUEST_ID,
    ATTR_SAMPLE_COUNT,
    ATTR_TRANSCRIPT,
    ATTR_VOICE_SCORE,
    ATTR_VOICE_USABLE,
    DOMAIN,
)
from .coordinator import OpenRecognitionCoordinator
from .entity import OpenRecognitionEntity
from .mapping import person_for_label, sensor_uids, stored_person_mappings


def _person_for_label(
    entry: ConfigEntry,
    label: str | None,
    enrollment: dict | None = None,
) -> str | None:
    return person_for_label(stored_person_mappings(entry.options, entry.data), label, enrollment)


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _enrollment_for_label(
    coordinator: OpenRecognitionCoordinator, label: str | None
) -> dict | None:
    if not label:
        return None
    for en in coordinator.data.enrollments:
        if en.get("label") == label:
            return en
    return None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: OpenRecognitionCoordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    stored: dict[str, SensorEntity] = {}

    def _entity_for(uid: str, factory) -> SensorEntity:
        existing = stored.get(uid)
        if existing is not None:
            return existing
        return factory()

    @callback
    def _sync() -> None:
        presence_by_uid = {}
        for row in coordinator.data.presence:
            uid = f"{entry.entry_id}_presence_{row.get('label', '')}"
            presence_by_uid.setdefault(uid, row)
        quality_by_uid = {}
        for enrollment in coordinator.data.enrollments:
            if enrollment.get("type") not in (None, "person"):
                continue
            uid = f"{entry.entry_id}_voice_quality_{enrollment.get('label', '')}"
            quality_by_uid.setdefault(uid, enrollment)

        match_uid = f"{entry.entry_id}_last_match"
        speaker_uid = f"{entry.entry_id}_last_speaker"
        webhook_uid = f"{entry.entry_id}_webhook"
        desired: dict[str, SensorEntity] = {}
        for uid in sensor_uids(
            entry.entry_id, coordinator.data.presence, coordinator.data.enrollments
        ):
            if uid == match_uid:
                desired[uid] = _entity_for(uid, lambda: LastMatchSensor(coordinator, entry))
            elif uid == speaker_uid:
                desired[uid] = _entity_for(uid, lambda: LastSpeakerSensor(coordinator, entry))
            elif uid == webhook_uid:
                desired[uid] = _entity_for(uid, lambda: WebhookSensor(coordinator, entry))
            elif uid in presence_by_uid:
                row = presence_by_uid[uid]
                desired[uid] = _entity_for(
                    uid, lambda row=row: PresenceSensor(coordinator, entry, row)
                )
            elif uid in quality_by_uid:
                enrollment = quality_by_uid[uid]
                desired[uid] = _entity_for(
                    uid,
                    lambda enrollment=enrollment: EnrollmentVoiceQualitySensor(
                        coordinator, entry, enrollment
                    ),
                )

        new = [entity for uid, entity in desired.items() if uid not in stored]
        stale = [entity for uid, entity in stored.items() if uid not in desired]
        stored.clear()
        stored.update(desired)
        if new:
            async_add_entities(new)
        for entity in stale:
            hass.async_create_task(entity.async_remove())

    _sync()
    entry.async_on_unload(coordinator.async_add_listener(_sync))


class LastMatchSensor(OpenRecognitionEntity, SensorEntity):
    """Last recognition match from webhook or service."""

    _attr_name = "Last match"
    _attr_icon = "mdi:account-voice"
    _attr_native_value: str | None = None

    def __init__(self, coordinator: OpenRecognitionCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry.entry_id)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_last_match"

    @property
    def native_value(self) -> str | None:
        return self.coordinator.data.last_match.label

    @property
    def extra_state_attributes(self) -> dict:
        m = self.coordinator.data.last_match
        return {
            ATTR_LABEL: m.label,
            ATTR_ENROLLMENT_ID: m.enrollment_id,
            ATTR_CONFIDENCE: m.confidence,
            ATTR_MODALITY: m.modality,
            ATTR_RECOGNITION_TYPE: m.recognition_type,
            ATTR_EVENT: m.event,
            ATTR_GATE: m.gate,
            ATTR_REASON: m.reason,
            ATTR_ACCEPTED: m.accepted,
            ATTR_TRANSCRIPT: m.transcript,
            ATTR_REQUEST_ID: m.request_id,
            ATTR_PERSON_ENTITY_ID: _person_for_label(
                self._entry,
                m.label,
                _enrollment_for_label(self.coordinator, m.label),
            ),
            "updated_at": m.updated_at.isoformat() if m.updated_at else None,
        }


class LastSpeakerSensor(OpenRecognitionEntity, SensorEntity):
    """Last identified speaker (voice / Assist)."""

    _attr_name = "Last speaker"
    _attr_icon = "mdi:microphone-message"
    _attr_native_value: str | None = None

    def __init__(self, coordinator: OpenRecognitionCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry.entry_id)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_last_speaker"

    @property
    def native_value(self) -> str | None:
        return self.coordinator.data.last_speaker.label

    @property
    def extra_state_attributes(self) -> dict:
        m = self.coordinator.data.last_speaker
        return {
            ATTR_LABEL: m.label,
            ATTR_ENROLLMENT_ID: m.enrollment_id,
            ATTR_CONFIDENCE: m.confidence,
            ATTR_MODALITY: m.modality,
            ATTR_RECOGNITION_TYPE: m.recognition_type,
            ATTR_EVENT: m.event,
            ATTR_GATE: m.gate,
            ATTR_REASON: m.reason,
            ATTR_ACCEPTED: m.accepted,
            ATTR_TRANSCRIPT: m.transcript,
            ATTR_REQUEST_ID: m.request_id,
            ATTR_PERSON_ENTITY_ID: _person_for_label(
                self._entry,
                m.label,
                _enrollment_for_label(self.coordinator, m.label),
            ),
            "updated_at": m.updated_at.isoformat() if m.updated_at else None,
        }


class WebhookSensor(OpenRecognitionEntity, SensorEntity):
    """Whether recognition webhooks reached this Home Assistant instance."""

    _attr_name = "Webhook"
    _attr_icon = "mdi:webhook"

    def __init__(self, coordinator: OpenRecognitionCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry.entry_id)
        self._attr_unique_id = f"{entry.entry_id}_webhook"

    @property
    def native_value(self) -> str:
        if self.coordinator.webhook_error:
            return "Failed"
        if self.coordinator.webhook_registered:
            return "Registered"
        return "Off"

    @property
    def extra_state_attributes(self) -> dict:
        return {"error": self.coordinator.webhook_error}


class PresenceSensor(OpenRecognitionEntity, SensorEntity):
    """Last seen time for an enrolled person, pet, or object."""

    _attr_icon = "mdi:account-clock"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(
        self,
        coordinator: OpenRecognitionCoordinator,
        entry: ConfigEntry,
        row: dict,
    ) -> None:
        super().__init__(coordinator, entry.entry_id)
        self._row = row
        self._entry = entry
        label = row.get("label", "unknown")
        self._attr_name = f"Presence {label}"
        self._attr_unique_id = f"{entry.entry_id}_presence_{label}"

    @property
    def native_value(self) -> datetime | None:
        raw = self._row.get("last_seen_at")
        return _parse_timestamp(raw if isinstance(raw, str) else None)

    @property
    def extra_state_attributes(self) -> dict:
        return {
            ATTR_ENROLLMENT_ID: self._row.get("enrollment_id"),
            ATTR_LABEL: self._row.get("label"),
            ATTR_MODALITY: self._row.get("last_modality"),
            ATTR_CONFIDENCE: self._row.get("confidence"),
            "last_camera_id": self._row.get("last_camera_id"),
            "last_seen_at": self._row.get("last_seen_at"),
            ATTR_PERSON_ENTITY_ID: _person_for_label(
                self._entry,
                self._row.get("label"),
                _enrollment_for_label(self.coordinator, self._row.get("label")),
            ),
        }

    def _handle_coordinator_update(self) -> None:
        label = self._row.get("label")
        for row in self.coordinator.data.presence:
            if row.get("label") == label:
                self._row = row
                break
        super()._handle_coordinator_update()


class EnrollmentVoiceQualitySensor(OpenRecognitionEntity, SensorEntity):
    """Voice enrollment quality score for automation guards."""

    _attr_icon = "mdi:account-voice"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "%"

    def __init__(
        self,
        coordinator: OpenRecognitionCoordinator,
        entry: ConfigEntry,
        enrollment: dict,
    ) -> None:
        super().__init__(coordinator, entry.entry_id)
        self._enrollment = enrollment
        label = enrollment.get("label", "unknown")
        self._attr_name = f"Voice quality {label}"
        self._attr_unique_id = f"{entry.entry_id}_voice_quality_{label}"

    @property
    def native_value(self) -> float | None:
        quality = self._enrollment.get("quality") or {}
        for mod in quality.get("modalities") or []:
            if mod.get("modality") == "audio":
                score = mod.get("score")
                return round(score * 100, 1) if score is not None else None
        return None

    @property
    def extra_state_attributes(self) -> dict:
        quality = self._enrollment.get("quality") or {}
        voice_mod = next(
            (m for m in (quality.get("modalities") or []) if m.get("modality") == "audio"),
            None,
        )
        return {
            ATTR_LABEL: self._enrollment.get("label"),
            ATTR_ENROLLMENT_ID: self._enrollment.get("id"),
            ATTR_SAMPLE_COUNT: self._enrollment.get("sample_count"),
            ATTR_VOICE_USABLE: voice_mod.get("usable") if voice_mod else None,
            ATTR_VOICE_SCORE: voice_mod.get("score") if voice_mod else None,
            "issues": voice_mod.get("issues") if voice_mod else [],
            ATTR_PERSON_ENTITY_ID: _person_for_label(
                self._entry, self._enrollment.get("label"), self._enrollment
            ),
        }

    def _handle_coordinator_update(self) -> None:
        eid = self._enrollment.get("id")
        for en in self.coordinator.data.enrollments:
            if en.get("id") == eid:
                self._enrollment = en
                break
        super()._handle_coordinator_update()
