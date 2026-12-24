"""Speaker context taken from a Wyoming transcript packet.

Home Assistant reads that packet during speech-to-text, then runs the
conversation agent in the same task. A context variable set while reading the
packet is still visible for that next step, whichever agent it is. A second
satellite gets its own task. The transcript text is never rewritten.
"""

from __future__ import annotations

import contextvars
from typing import Any

_TRANSCRIPT_EVENTS = frozenset({"transcript", "transcript-start"})

_speaker: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "openrecognition_speaker",
    default=None,
)


def remember_speaker(speaker: dict[str, Any] | None) -> None:
    """Remember who spoke for the rest of this Assist turn."""
    _speaker.set(speaker)


def remembered_speaker() -> dict[str, Any] | None:
    """Return the speaker stored from the Wyoming transcript in this task."""
    return _speaker.get()


def note_wyoming_event(
    event_type: str | None, data: dict[str, Any] | None
) -> dict[str, Any] | None:
    """Remember a known speaker from a transcript packet. Leave other packets alone."""
    if event_type not in _TRANSCRIPT_EVENTS or not isinstance(data, dict):
        return None
    context = data.get("context")
    speaker = speaker_from_transcript_context(context if isinstance(context, dict) else None)
    if speaker is not None:
        remember_speaker(speaker)
    return speaker


def attach_person_entity(
    speaker: dict[str, Any] | None,
    mappings: dict[str, str] | None,
) -> dict[str, Any] | None:
    """Fill in the Home Assistant person from the integration options, when the packet has none."""
    if not speaker or speaker.get("person_entity_id") or not mappings:
        return speaker
    try:
        from .mapping import person_for_label
    except ImportError:  # tests load this file outside the package
        from mapping import person_for_label

    name = speaker.get("name")
    person = person_for_label(mappings, name if isinstance(name, str) else None)
    if not person:
        return speaker
    return {**speaker, "person_entity_id": person}


def prompt_for_next_conversation(existing: str | None) -> str | None:
    """Add the speaker from the transcript packet to this conversation, once."""
    speaker = remembered_speaker()
    if not speaker:
        return (existing or "").strip() or None
    remember_speaker(None)
    return speaker_system_prompt(speaker, existing)


def speaker_from_transcript_context(context: dict[str, Any] | None) -> dict[str, Any] | None:
    """Read ``context.speaker``, or the known label inside ``context.openrecognition``."""
    if not isinstance(context, dict):
        return None
    speaker = context.get("speaker")
    if isinstance(speaker, dict):
        name = speaker.get("name")
        if isinstance(name, str) and name.strip() and name.strip().lower() != "unknown":
            found: dict[str, Any] = {"name": name.strip()}
            for key in ("id", "person_entity_id"):
                value = speaker.get(key)
                if isinstance(value, str) and value.strip():
                    found[key] = value.strip()
            confidence = speaker.get("confidence")
            if isinstance(confidence, int | float):
                found["confidence"] = confidence
            return found
    details = context.get("openrecognition")
    if not isinstance(details, dict) or not details.get("accepted"):
        return None
    name = details.get("label")
    if not isinstance(name, str) or not name.strip() or name.strip().lower() == "unknown":
        return None
    found = {"name": name.strip()}
    enrollment_id = details.get("enrollment_id")
    if isinstance(enrollment_id, str) and enrollment_id.strip():
        found["id"] = enrollment_id.strip()
    person = details.get("person_entity_id")
    if isinstance(person, str) and person.strip():
        found["person_entity_id"] = person.strip()
    confidence = details.get("confidence")
    if isinstance(confidence, int | float):
        found["confidence"] = confidence
    return found


def speaker_system_prompt(speaker: dict[str, Any] | None, existing: str | None) -> str | None:
    """Add who is speaking to a system prompt. Leave the spoken words alone."""
    name = ""
    if speaker:
        raw = speaker.get("name")
        if isinstance(raw, str):
            name = raw.strip()
    if not name or name.lower() == "unknown":
        text = (existing or "").strip()
        return text or None
    person = speaker.get("person_entity_id") if speaker else None
    if isinstance(person, str) and person.strip():
        line = (
            f"The person speaking is {name} ({person.strip()}). "
            "Use this as context about who is talking. "
            "Do not repeat their name unless it is needed."
        )
    else:
        line = (
            f"The person speaking is {name}. "
            "Use this as context about who is talking. "
            "Do not repeat their name unless it is needed."
        )
    text = (existing or "").strip()
    if text:
        return f"{text}\n{line}"
    return line
