"""Watch Wyoming transcript packets and pass the speaker to the next conversation.

Home Assistant's Wyoming speech-to-text keeps the transcript text and drops
``context``. The packet is still read in this process, so we look at it there
and add the speaker to whichever conversation agent Assist calls next.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from .assist_context import (
    attach_person_entity,
    note_wyoming_event,
    prompt_for_next_conversation,
    remember_speaker,
    remembered_speaker,
)
from .mapping import stored_person_mappings

_LOGGER = logging.getLogger(__name__)

_hass: Any = None
_entry_ids: set[str] = set()
_original_read: Callable[..., Awaitable[Any]] | None = None
_original_converse: Callable[..., Awaitable[Any]] | None = None


def async_start_wyoming_speaker_bridge(hass: Any, entry_id: str) -> None:
    """Start watching transcript packets. Safe to call once per config entry."""
    global _hass
    if entry_id in _entry_ids:
        return
    if not _entry_ids and not _install():
        return
    _hass = hass
    _entry_ids.add(entry_id)


def async_stop_wyoming_speaker_bridge(entry_id: str) -> None:
    """Stop watching when the last config entry unloads."""
    global _hass
    if entry_id not in _entry_ids:
        return
    _entry_ids.discard(entry_id)
    if not _entry_ids:
        _remove()
        _hass = None


def _install() -> bool:
    global _original_read, _original_converse
    try:
        from wyoming.client import AsyncClient
    except ImportError:
        _LOGGER.warning("Wyoming is not installed, so OpenRecognition cannot read speaker context")
        return False
    try:
        from homeassistant.components import conversation
        from homeassistant.components.conversation import agent_manager
    except ImportError:
        _LOGGER.warning("Conversation is not available, so speaker context cannot be passed on")
        return False

    _original_read = AsyncClient.read_event
    _original_converse = agent_manager.async_converse

    async def read_event(self: Any) -> Any:
        assert _original_read is not None
        event = await _original_read(self)
        if event is not None:
            event_type = getattr(event, "type", None)
            speaker = note_wyoming_event(event_type, getattr(event, "data", None))
            if speaker and event_type == "transcript":
                _LOGGER.info("Wyoming transcript identified %s", speaker.get("name"))
        return event

    async def async_converse(*args: Any, **kwargs: Any) -> Any:
        assert _original_converse is not None
        speaker = remembered_speaker()
        if speaker is not None:
            remember_speaker(attach_person_entity(speaker, _person_mappings()))
        kwargs["extra_system_prompt"] = prompt_for_next_conversation(
            kwargs.get("extra_system_prompt")
        )
        if speaker and speaker.get("name"):
            _LOGGER.info("Passing speaker %s to the conversation agent", speaker["name"])
        return await _original_converse(*args, **kwargs)

    AsyncClient.read_event = read_event  # type: ignore[method-assign]
    agent_manager.async_converse = async_converse
    conversation.async_converse = async_converse
    return True


def _remove() -> None:
    global _original_read, _original_converse
    if _original_read is not None:
        try:
            from wyoming.client import AsyncClient

            AsyncClient.read_event = _original_read  # type: ignore[method-assign]
        except ImportError:
            pass
        _original_read = None
    if _original_converse is not None:
        try:
            from homeassistant.components import conversation
            from homeassistant.components.conversation import agent_manager

            agent_manager.async_converse = _original_converse
            conversation.async_converse = _original_converse
        except ImportError:
            pass
        _original_converse = None


def _person_mappings() -> dict[str, str]:
    """Person mappings from every loaded OpenRecognition config entry."""
    if _hass is None:
        return {}
    merged: dict[str, str] = {}
    for entry_id in _entry_ids:
        entry = _hass.config_entries.async_get_entry(entry_id)
        if entry is None:
            continue
        merged.update(stored_person_mappings(entry.options, entry.data))
    return merged
