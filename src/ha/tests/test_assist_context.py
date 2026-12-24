"""Speaker prompt helpers. These do not need a Home Assistant install."""

import sys
from pathlib import Path

COMPONENT_ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "openrecognition"
sys.path.insert(0, str(COMPONENT_ROOT))

from assist_context import (
    attach_person_entity,
    note_wyoming_event,
    prompt_for_next_conversation,
    remember_speaker,
    remembered_speaker,
    speaker_from_transcript_context,
    speaker_system_prompt,
)


def test_known_speaker_is_read_from_context_speaker():
    speaker = speaker_from_transcript_context(
        {
            "speaker": {
                "name": "Luke",
                "id": "enr-1",
                "person_entity_id": "person.luke",
                "confidence": 0.91,
            },
            "openrecognition": {"transcript": "turn on the lights"},
        }
    )
    assert speaker["name"] == "Luke"
    assert speaker["person_entity_id"] == "person.luke"


def test_unknown_and_rejected_speakers_are_omitted():
    assert speaker_from_transcript_context({"speaker": {"name": "unknown"}}) is None
    assert (
        speaker_from_transcript_context({"openrecognition": {"accepted": False, "label": "Luke"}})
        is None
    )
    assert (
        speaker_from_transcript_context(
            {
                "openrecognition": {
                    "accepted": True,
                    "label": "Luke",
                    "enrollment_id": "enr-1",
                    "confidence": 0.8,
                }
            }
        )["name"]
        == "Luke"
    )


def test_system_prompt_does_not_rewrite_the_transcript():
    transcript = "turn on the kitchen lights"
    prompt = speaker_system_prompt(
        {"name": "Luke", "person_entity_id": "person.luke"},
        "Existing instruction.",
    )
    assert transcript not in prompt
    assert prompt.startswith("Existing instruction.")
    assert "The person speaking is Luke (person.luke)." in prompt
    assert speaker_system_prompt(None, None) is None
    assert speaker_system_prompt({"name": "unknown"}, None) is None
    named = speaker_system_prompt({"name": "Luke"}, None)
    assert named is not None
    assert named.startswith("The person speaking is Luke.")
    assert transcript not in named


def test_speaker_is_remembered_for_this_task_only():
    remember_speaker(None)
    assert remembered_speaker() is None
    remember_speaker({"name": "Luke"})
    assert remembered_speaker()["name"] == "Luke"
    remember_speaker(None)
    assert remembered_speaker() is None


def test_transcript_packet_is_passed_to_the_next_conversation_only():
    transcript = "turn on the kitchen lights"
    remember_speaker(None)
    assert note_wyoming_event("audio-chunk", {"context": {"speaker": {"name": "Luke"}}}) is None
    assert remembered_speaker() is None
    speaker = note_wyoming_event(
        "transcript",
        {
            "text": transcript,
            "context": {
                "speaker": {"name": "Luke", "person_entity_id": "person.luke"},
                "openrecognition": {"transcript": transcript},
            },
        },
    )
    assert speaker["name"] == "Luke"
    prompt = prompt_for_next_conversation("Be brief.")
    assert prompt is not None
    assert prompt.startswith("Be brief.")
    assert "The person speaking is Luke (person.luke)." in prompt
    assert transcript not in prompt
    assert prompt_for_next_conversation("Be brief.") == "Be brief."


def test_options_mapping_fills_the_person_when_the_packet_has_none():
    speaker = {"name": "Luke", "id": "enr-1"}
    mapped = attach_person_entity(speaker, {"Luke": "person.luke"})
    assert mapped["person_entity_id"] == "person.luke"
    assert mapped["id"] == "enr-1"
    already = {"name": "Luke", "person_entity_id": "person.luke_enrollment"}
    assert attach_person_entity(already, {"Luke": "person.other"}) == already
