"""Static MCP tool/resource metadata (shared by server, API, and web UI)."""

from __future__ import annotations

from typing import TypedDict


class McpToolMeta(TypedDict):
    name: str
    description: str
    scope: str


class McpResourceMeta(TypedDict):
    uri: str
    name: str
    description: str
    scope: str


MCP_TOOLS: list[McpToolMeta] = [
    {
        "name": "get_setup",
        "description": (
            "See what is configured: hardware, models, library quality, Wyoming, MQTT, "
            "and a checklist. Call this first when helping with setup."
        ),
        "scope": "read",
    },
    {
        "name": "recommend_setup",
        "description": (
            "Get the next setup steps and which MCP tools to call. "
            "Use after get_setup or when the user asks what to do next."
        ),
        "scope": "read",
    },
    {
        "name": "get_access",
        "description": "See which permissions and MCP tools this API key has.",
        "scope": "read",
    },
    {
        "name": "get_health",
        "description": "Server version, hardware, loaded models, and maintenance flag.",
        "scope": "read",
    },
    {
        "name": "get_capabilities",
        "description": "Modalities, recognition types, and enabled endpoints.",
        "scope": "read",
    },
    {
        "name": "get_overview",
        "description": "Library readiness, profiles that need attention, and recent matches.",
        "scope": "read",
    },
    {
        "name": "list_enrollments",
        "description": "List enrolled identities. Optional type or name search.",
        "scope": "read",
    },
    {
        "name": "get_enrollment",
        "description": "Get one profile, including sample count and quality.",
        "scope": "read",
    },
    {
        "name": "list_samples",
        "description": "List samples stored on one profile.",
        "scope": "read",
    },
    {
        "name": "evaluate_enrollment",
        "description": "Score whether a profile has enough usable samples.",
        "scope": "read",
    },
    {
        "name": "get_presence",
        "description": "Last-seen summary per enrolled label (who was detected recently).",
        "scope": "read",
    },
    {
        "name": "list_activity",
        "description": "Recent recognition events. Optional label, modality, or profile filter.",
        "scope": "read",
    },
    {
        "name": "get_integrations",
        "description": "Wyoming, MQTT, webhook, and MCP status. Secrets are omitted.",
        "scope": "read",
    },
    {
        "name": "discover_integrations",
        "description": "Look for Wyoming speech-to-text and Home Assistant on the local network.",
        "scope": "read",
    },
    {
        "name": "test_wyoming_upstream",
        "description": (
            "Check that the upstream speech-to-text URI answers. Uses the saved URI if omitted."
        ),
        "scope": "read",
    },
    {
        "name": "test_home_assistant",
        "description": "Check that a Home Assistant URL answers. Uses the saved URL if omitted.",
        "scope": "read",
    },
    {
        "name": "audio_gate",
        "description": "Fast speech vs noise gate; use before full speaker identification.",
        "scope": "recognize",
    },
    {
        "name": "recognize_audio",
        "description": "Speaker ID on a local audio file (WAV/FLAC/MP3). Optional gate-only mode.",
        "scope": "recognize",
    },
    {
        "name": "recognize_image",
        "description": "Face, pet, and object recognition on a local image file.",
        "scope": "recognize",
    },
    {
        "name": "recognize_image_url",
        "description": "Recognize from an HTTP(S) image URL (e.g. Frigate snapshot).",
        "scope": "recognize",
    },
    {
        "name": "recognize_video",
        "description": "Recognize faces, pets, objects, and speakers in a local video clip.",
        "scope": "recognize",
    },
    {
        "name": "enroll_from_paths",
        "description": "Create an enrollment from one or more local media file paths.",
        "scope": "enroll",
    },
    {
        "name": "add_samples",
        "description": "Add local audio, photo, or video files to an existing profile.",
        "scope": "enroll",
    },
    {
        "name": "add_sample_from_url",
        "description": "Add a photo sample to a profile from a web address.",
        "scope": "enroll",
    },
    {
        "name": "update_enrollment",
        "description": "Change a profile name, threshold, enabled flag, or learning settings.",
        "scope": "update",
    },
    {
        "name": "delete_sample",
        "description": "Remove one sample from a profile.",
        "scope": "update",
    },
    {
        "name": "delete_enrollment",
        "description": "Remove a profile from the library.",
        "scope": "delete",
    },
    {
        "name": "get_settings",
        "description": "Read recognition, idle-unload, and related settings. Secrets are omitted.",
        "scope": "admin",
    },
    {
        "name": "update_settings",
        "description": (
            "Change recognition thresholds, inference backend, idle unload, or maintenance. "
            "TLS, SSO, and passwords are not accepted."
        ),
        "scope": "admin",
    },
    {
        "name": "get_models",
        "description": (
            "List model files, which ones are suggested for this hardware, and what is in use."
        ),
        "scope": "admin",
    },
    {
        "name": "download_models",
        "description": (
            "Download suggested models, or specific catalog keys. Omit keys to fetch the defaults."
        ),
        "scope": "admin",
    },
    {
        "name": "set_active_model",
        "description": "Use a downloaded model for its category.",
        "scope": "admin",
    },
    {
        "name": "set_hardware_tier",
        "description": (
            "Override detected hardware size: pi, mini, desktop, or server. Null uses detection."
        ),
        "scope": "admin",
    },
    {
        "name": "update_wyoming",
        "description": (
            "Change Wyoming / Home Assistant Assist settings such as URIs and speaker tagging."
        ),
        "scope": "admin",
    },
    {
        "name": "update_mqtt",
        "description": "Change MQTT broker settings. The password is write-only.",
        "scope": "admin",
    },
    {
        "name": "test_mqtt",
        "description": "Test the MQTT broker. Uses saved host and credentials when omitted.",
        "scope": "admin",
    },
    {
        "name": "create_webhook",
        "description": "Send recognition events to an HTTP URL.",
        "scope": "admin",
    },
    {
        "name": "delete_webhook",
        "description": "Remove a webhook subscription.",
        "scope": "admin",
    },
]

MCP_RESOURCES: list[McpResourceMeta] = [
    {
        "uri": "openrecognition://setup",
        "name": "setup",
        "description": "JSON from GET /v1/setup",
        "scope": "read",
    },
    {
        "uri": "openrecognition://health",
        "name": "health",
        "description": "JSON from GET /health",
        "scope": "read",
    },
    {
        "uri": "openrecognition://capabilities",
        "name": "capabilities",
        "description": "JSON from GET /v1/capabilities",
        "scope": "read",
    },
    {
        "uri": "openrecognition://overview",
        "name": "overview",
        "description": "JSON from GET /v1/console/overview",
        "scope": "read",
    },
    {
        "uri": "openrecognition://enrollments",
        "name": "enrollments",
        "description": "JSON list from GET /v1/enrollments",
        "scope": "read",
    },
    {
        "uri": "openrecognition://integrations",
        "name": "integrations",
        "description": "JSON from GET /v1/integrations",
        "scope": "read",
    },
]

SUGGESTED_MCP_SCOPES = ["read", "recognize", "enroll"]
