"""Person-mapping helpers with no Home Assistant imports."""

from __future__ import annotations

import re
from typing import Any

# Same key as const.CONF_PERSON_MAPPINGS. Kept literal so this module can be
# imported in unit tests without the Home Assistant package.
PERSON_MAPPINGS = "person_mappings"


def mapping_field_key(label: str) -> str:
    """Stable options-field key for an enrollment label."""
    slug = re.sub(r"[^a-z0-9_]+", "_", label.strip().lower()).strip("_")
    return f"person_{slug or 'label'}"


def mapping_fields(enrollments: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """Return unique ``(field_key, label)`` pairs in enrollment order."""
    seen_keys: set[str] = set()
    seen_labels: set[str] = set()
    fields: list[tuple[str, str]] = []
    for enrollment in enrollments:
        label = enrollment.get("label")
        if not isinstance(label, str) or not label or label in seen_labels:
            continue
        base = mapping_field_key(label)
        key = base
        suffix = 2
        while key in seen_keys:
            key = f"{base}_{suffix}"
            suffix += 1
        seen_keys.add(key)
        seen_labels.add(label)
        fields.append((key, label))
    return fields


def mappings_from_input(
    user_input: dict[str, Any],
    fields: list[tuple[str, str]],
) -> dict[str, str]:
    """Build ``label -> person entity`` from an options form submission."""
    mappings: dict[str, str] = {}
    for key, label in fields:
        value = user_input.get(key)
        if isinstance(value, str) and value:
            mappings[label] = value
    return mappings


def stored_person_mappings(
    options: dict[str, Any] | None,
    data: dict[str, Any] | None,
) -> dict[str, str]:
    """Read mappings saved on the config entry.

    Options win when the key is present, including an empty mapping the user cleared.
    """
    if options is not None and PERSON_MAPPINGS in options:
        raw = options.get(PERSON_MAPPINGS) or {}
    elif data is not None and PERSON_MAPPINGS in data:
        raw = data.get(PERSON_MAPPINGS) or {}
    else:
        raw = {}
    if not isinstance(raw, dict):
        return {}
    return {str(key): str(value) for key, value in raw.items() if value}


def person_for_label(
    mappings: dict[str, str],
    label: str | None,
    enrollment: dict[str, Any] | None = None,
) -> str | None:
    """Resolve a Home Assistant person entity for an enrollment label."""
    if enrollment:
        external_ids = enrollment.get("external_ids") or {}
        ha_person = external_ids.get("homeassistant")
        if ha_person:
            return str(ha_person)
    if not label:
        return None
    return mappings.get(label) or mappings.get(label.lower())


def sensor_uids(
    entry_id: str,
    presence: list[dict[str, Any]],
    enrollments: list[dict[str, Any]],
) -> list[str]:
    """Entity unique ids that should exist for the current catalog."""
    uids = [
        f"{entry_id}_last_match",
        f"{entry_id}_last_speaker",
        f"{entry_id}_webhook",
    ]
    seen = set(uids)
    for row in presence:
        uid = f"{entry_id}_presence_{row.get('label', '')}"
        if uid not in seen:
            seen.add(uid)
            uids.append(uid)
    for enrollment in enrollments:
        if enrollment.get("type") not in (None, "person"):
            continue
        uid = f"{entry_id}_voice_quality_{enrollment.get('label', '')}"
        if uid not in seen:
            seen.add(uid)
            uids.append(uid)
    return uids
