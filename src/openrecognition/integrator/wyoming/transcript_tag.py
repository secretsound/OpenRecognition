"""Optional speaker notes on an STT transcript.

When extras are enabled the packet looks like::

    turn on the kitchen lights

    Speaker: Luke (92%)
    Also matched: Ada (41%)
    Sounds: bark (81%), glass break (44%)

The spoken words stay first and unchanged. Parse with :func:`parse_speaker_tag`.
Older forms are still accepted: ``[speaker: Luke] words``, and the header
block that ended with ``[transcript]``.
"""

from __future__ import annotations

import re
from typing import Any

# [speaker: Luke] What's the weather today?
SPEAKER_TAG_RE = re.compile(
    r"^\[speaker:\s*(?P<name>[^\]]+)\]\s*",
    re.IGNORECASE,
)
SPEAKER_SECTION_RE = re.compile(r"^\[speaker(?:\|[^\]]*)?\]\s*$", re.IGNORECASE)
TRANSCRIPT_MARK = "[transcript]"
SOUNDS_MARK = "[sounds]"
TRANSCRIPT_MARK_RE = re.compile(r"^\[transcript\]\s*", re.IGNORECASE | re.MULTILINE)
SPEAKER_NOTE_RE = re.compile(
    r"^Speaker:\s*(?P<name>.+?)(?:\s*\([^)]*\))?\s*$",
    re.IGNORECASE | re.MULTILINE,
)
SPEAKERS_NOTE_RE = re.compile(
    r"^Speakers:\s*(?P<name>[^,\n(]+)",
    re.IGNORECASE | re.MULTILINE,
)
NOTE_BLOCK_RE = re.compile(
    r"\n\n(?:Speaker:|Also matched:|Speakers:|Sounds:)",
    re.IGNORECASE,
)


def format_speaker_tag(name: str) -> str:
    """Build the legacy speaker prefix for a matched enrollment label."""
    cleaned = " ".join(name.split())
    return f"[speaker: {cleaned}]"


def apply_speaker_tag(text: str, tag: str) -> str:
    stripped = text.strip()
    if not stripped:
        return text
    return f"{tag} {stripped}"


def _command_text(text: str) -> str | None:
    match = TRANSCRIPT_MARK_RE.search(text)
    if match:
        return text[match.end() :].lstrip()
    note = NOTE_BLOCK_RE.search(text)
    if note:
        return text[: note.start()].strip()
    if "\n\n" in text and (
        SPEAKER_SECTION_RE.match(text.splitlines()[0] if text.splitlines() else "")
        or text.lower().startswith("[sounds]")
        or text.lower().startswith("[confidence]")
    ):
        return text.split("\n\n", 1)[1]
    return None


def parse_speaker_tag(text: str) -> tuple[str | None, str]:
    """Return ``(speaker_name, command_text)`` from a tagged transcript.

    Current form: spoken words, blank line, then ``Speaker: Luke (92%)``.
    Old one-line form: ``[speaker: Luke] turn on the lights``.
    Header form: ``[speaker]`` or ``[speaker|confidence]``, name rows, blank
    line, then ``[transcript]`` and the STT text.
    """
    command = _command_text(text)

    inline = SPEAKER_TAG_RE.match(text)
    if inline:
        name = inline.group("name").strip()
        if command is None:
            command = text[inline.end() :].lstrip()
        return name, command

    lines = text.splitlines()
    if lines and SPEAKER_SECTION_RE.match(lines[0]):
        for line in lines[1:]:
            stripped = line.strip()
            if not stripped or stripped.startswith("["):
                break
            name = stripped.split(":", 1)[0].strip()
            if name:
                return name, command if command is not None else text
        return None, command if command is not None else text

    note = SPEAKER_NOTE_RE.search(text) or SPEAKERS_NOTE_RE.search(text)
    if note:
        name = note.group("name").strip()
        if name:
            return name, command if command is not None else text

    return None, text


def tag_transcript_text(text: str, *, enabled: bool, speaker: str | None) -> str:
    """Append a speaker note when tagging is enabled and a speaker was matched."""
    if not enabled or not speaker or not text.strip():
        return text
    return format_transcript_message(text, speaker=speaker, tag_speaker=True)


def _pct(value: Any) -> str | None:
    if not isinstance(value, (int, float)):
        return None
    return f"{round(float(value) * 100)}%"


def _person_row(label: str, confidence: Any, *, include_confidence: bool) -> str:
    pct = _pct(confidence) if include_confidence else None
    return f"{label} ({pct})" if pct else label


def _named_candidates(candidates: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in candidates or []:
        label = str(item.get("label") or "").strip()
        if not label or label.lower() == "unknown":
            continue
        rows.append(item)
    return rows


def _passed_candidates(
    candidates: list[dict[str, Any]] | None,
    speaker: str | None,
) -> list[dict[str, Any]]:
    """People who cleared their own bar, with the chosen speaker first."""
    passed = [item for item in _named_candidates(candidates) if item.get("accepted") is True]
    primary = (speaker or "").strip().lower()

    def sort_key(item: dict[str, Any]) -> tuple[int, float]:
        label = str(item.get("label") or "").strip().lower()
        score = float(item.get("confidence") or 0.0)
        return (0 if primary and label == primary else 1, -score)

    passed.sort(key=sort_key)
    return passed


def _candidate_rows(
    candidates: list[dict[str, Any]] | None,
    *,
    include_confidence: bool,
) -> list[str]:
    return [
        _person_row(str(item.get("label")), item.get("confidence"), include_confidence=include_confidence)
        for item in _named_candidates(candidates)
    ]


def _sound_rows(
    events: list[dict[str, Any]] | None,
    *,
    include_confidence: bool,
) -> list[str]:
    rows: list[str] = []
    for item in events or []:
        label = str(item.get("label") or "").strip()
        if not label or label.lower() == "speech":
            continue
        rows.append(_person_row(label, item.get("confidence"), include_confidence=include_confidence))
    return rows


def format_transcript_message(
    text: str,
    *,
    speaker: str | None = None,
    confidence: float | None = None,
    candidates: list[dict[str, Any]] | None = None,
    sound_events: list[dict[str, Any]] | None = None,
    tag_speaker: bool = False,
    include_confidence: bool = False,
    include_candidates: bool = False,
    include_sound_events: bool = False,
) -> str:
    """Keep the spoken words first, then add plain speaker and sound notes."""
    notes: list[str] = []
    if include_candidates:
        rows = _candidate_rows(candidates, include_confidence=include_confidence)
        if rows:
            notes.append("Speakers: " + ", ".join(rows))
    elif tag_speaker:
        passed = _passed_candidates(candidates, speaker)
        if passed:
            primary = passed[0]
            notes.append(
                "Speaker: "
                + _person_row(
                    str(primary.get("label")),
                    primary.get("confidence"),
                    include_confidence=include_confidence,
                )
            )
            others = [
                _person_row(
                    str(item.get("label")),
                    item.get("confidence"),
                    include_confidence=include_confidence,
                )
                for item in passed[1:]
            ]
            if others:
                notes.append("Also matched: " + ", ".join(others))
        elif speaker:
            notes.append(
                "Speaker: "
                + _person_row(speaker, confidence, include_confidence=include_confidence)
            )

    if include_sound_events:
        sounds = _sound_rows(sound_events, include_confidence=include_confidence)
        if sounds:
            notes.append("Sounds: " + ", ".join(sounds))

    if not notes:
        return text

    body = text.strip()
    if not body:
        return "\n".join(notes)
    return body + "\n\n" + "\n".join(notes)
