"""Person mapping and sensor identity helpers."""

import sys
from pathlib import Path

COMPONENT_ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "openrecognition"
sys.path.insert(0, str(COMPONENT_ROOT))

from const import CONF_PERSON_MAPPINGS
from mapping import (
    PERSON_MAPPINGS,
    mapping_fields,
    mappings_from_input,
    person_for_label,
    sensor_uids,
    stored_person_mappings,
)


def test_mapping_key_matches_const():
    assert PERSON_MAPPINGS == CONF_PERSON_MAPPINGS


def test_mapping_fields_are_unique_for_similar_labels():
    fields = mapping_fields(
        [
            {"label": "Jane Doe"},
            {"label": "jane_doe"},
            {"label": "Jane Doe"},
        ]
    )
    assert fields == [("person_jane_doe", "Jane Doe"), ("person_jane_doe_2", "jane_doe")]


def test_mappings_from_input_skips_blank_values():
    fields = [("person_luke", "luke"), ("person_jane", "jane")]
    assert mappings_from_input(
        {"person_luke": "person.luke", "person_jane": ""},
        fields,
    ) == {"luke": "person.luke"}


def test_stored_mappings_prefer_options_even_when_cleared():
    options = {"person_mappings": {}}
    data = {"person_mappings": {"luke": "person.luke"}}
    assert stored_person_mappings(options, data) == {}


def test_stored_mappings_fall_back_to_entry_data():
    assert stored_person_mappings({}, {"person_mappings": {"luke": "person.luke"}}) == {
        "luke": "person.luke"
    }


def test_external_id_overrides_options_map():
    mappings = {"luke": "person.other"}
    enrollment = {"label": "luke", "external_ids": {"homeassistant": "person.luke"}}
    assert person_for_label(mappings, "luke", enrollment) == "person.luke"


def test_sensor_uids_add_and_drop_with_the_catalog():
    first = sensor_uids(
        "entry",
        [{"label": "luke"}, {"label": "rex"}],
        [
            {"label": "luke", "type": "person"},
            {"label": "jane", "type": "person"},
            {"label": "rex", "type": "pet"},
        ],
    )
    second = sensor_uids("entry", [], [{"label": "jane", "type": "person"}])
    assert first == [
        "entry_last_match",
        "entry_last_speaker",
        "entry_webhook",
        "entry_presence_luke",
        "entry_presence_rex",
        "entry_voice_quality_luke",
        "entry_voice_quality_jane",
    ]
    assert "entry_voice_quality_rex" not in first
    assert "entry_presence_luke" not in second
    assert "entry_voice_quality_jane" in second
    assert second[:3] == ["entry_last_match", "entry_last_speaker", "entry_webhook"]
