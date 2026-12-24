"""Read-only setup snapshot and recommendations for operators and MCP clients."""

from __future__ import annotations

from typing import Any

from openrecognition.api.deps import library_limited_ids
from openrecognition.api.integrations_mqtt import mqtt_settings_out
from openrecognition.api.integrations_wyoming import wyoming_settings_out
from openrecognition.app_state import AppState
from openrecognition.gallery.model_registry import build_status

SAFE_SETTINGS_KEYS = frozenset(
    {
        "maintenance_mode",
        "enrollment_media_retention",
        "inference_backend",
        "default_min_confidence",
        "default_return_unknown",
        "default_include_sound_events",
        "recognition_log_retention_days",
        "model_idle_unload_minutes",
        "onnx_intra_op_threads",
        "public_url",
        "behind_proxy",
        "display_language",
        "display_timezone",
        "health_detail_public",
    }
)

SAFE_SETTINGS_VIEW_KEYS = (
    "maintenance_mode",
    "enrollment_media_retention",
    "inference_backend",
    "inference_status",
    "feature_flags",
    "default_min_confidence",
    "default_return_unknown",
    "default_include_sound_events",
    "recognition_log_retention_days",
    "hardware",
    "model_idle_unload_minutes",
    "public_url",
    "behind_proxy",
    "display_language",
    "display_timezone",
    "health_detail_public",
    "mqtt_enabled",
    "mqtt_host",
    "mqtt_port",
    "mqtt_topic_prefix",
)


def _needs_attention(enrollment: dict[str, Any], quality: Any) -> bool:
    if not enrollment.get("enabled", True):
        return False
    if int(enrollment.get("sample_count") or 0) <= 0:
        return True
    if int(enrollment.get("outdated_sample_count") or 0) > 0:
        return True
    if quality is None:
        return True
    usable = quality.usable if hasattr(quality, "usable") else quality.get("usable")
    return not usable


def _quality_issues(quality: Any) -> list[str]:
    if quality is None:
        return []
    if hasattr(quality, "issues"):
        return list(quality.issues or [])
    return list(quality.get("issues") or [])


def _model_snapshot(state: AppState) -> dict[str, Any]:
    raw = build_status(
        state.db,
        model_dir=state.settings.models_dir,
        search_dirs=state.settings.model_search_dirs,
        tier=state.hardware_info()["effective"],
        hardware=state.hardware_info(),
        threads=state.thread_info(),
        inference=state.inference_policy.status(),
        inference_backend=state.inference_policy.backend,
    )
    categories: list[dict[str, Any]] = []
    missing_keys: list[str] = []
    inactive_suggested: list[dict[str, str]] = []
    reenroll: list[dict[str, Any]] = []
    for category in raw["categories"]:
        rows = [row for row in raw["catalog"] if row["category"] == category["id"]]
        active = next((row for row in rows if row["active"]), None)
        suggested = next((row for row in rows if row["suggested"]), None)
        item = {
            "id": category["id"],
            "label": category["label"],
            "active_key": active["key"] if active else None,
            "active_label": active["label"] if active else None,
            "active_on_disk": bool(active and active["on_disk"]),
            "suggested_key": suggested["key"] if suggested else None,
            "suggested_label": suggested["label"] if suggested else None,
            "suggested_on_disk": bool(suggested and suggested["on_disk"]),
            "suggested_fit": suggested["fit"] if suggested else None,
            "reenroll_count": int(active["reenroll_count"]) if active else 0,
        }
        if suggested and not suggested["on_disk"] and suggested["key"] not in missing_keys:
            missing_keys.append(suggested["key"])
        if (
            suggested
            and suggested["on_disk"]
            and active
            and suggested["key"] != active["key"]
        ):
            inactive_suggested.append(
                {
                    "category": category["id"],
                    "key": suggested["key"],
                    "label": suggested["label"],
                }
            )
        if active and active["reenroll_count"]:
            reenroll.append(
                {
                    "category": category["id"],
                    "label": category["label"],
                    "model": active["label"],
                    "count": int(active["reenroll_count"]),
                }
            )
        categories.append(item)
    presets = [
        {
            "id": preset["id"],
            "label": preset["label"],
            "complete": preset["complete"],
            "missing_keys": list(preset["missing_keys"]),
        }
        for preset in raw["presets"]
    ]
    return {
        "hardware_tier": raw["hardware"]["effective"],
        "inference_backend": raw["inference_backend"],
        "categories": categories,
        "presets": presets,
        "missing_suggested_keys": missing_keys,
        "inactive_suggested": inactive_suggested,
        "reenroll": reenroll,
        "threads": raw["threads"],
    }


def slim_models_status(payload: dict[str, Any]) -> dict[str, Any]:
    """Keep the model catalog small enough for an MCP client."""
    catalog = []
    for row in payload.get("catalog") or []:
        catalog.append(
            {
                "key": row.get("key"),
                "label": row.get("label"),
                "category": row.get("category"),
                "version": row.get("version"),
                "on_disk": row.get("on_disk"),
                "active": row.get("active"),
                "suggested": row.get("suggested"),
                "fit": row.get("fit"),
                "hardware": row.get("hardware"),
                "hardware_note": row.get("hardware_note"),
                "reenroll_count": row.get("reenroll_count"),
                "origin": row.get("origin"),
            }
        )
    return {
        "hardware": payload.get("hardware"),
        "threads": payload.get("threads"),
        "inference_backend": payload.get("inference_backend"),
        "loaded_models": payload.get("loaded_models"),
        "categories": payload.get("categories"),
        "presets": payload.get("presets"),
        "catalog": catalog,
    }


def safe_settings_view(payload: dict[str, Any]) -> dict[str, Any]:
    return {key: payload[key] for key in SAFE_SETTINGS_VIEW_KEYS if key in payload}


def _library_snapshot(state: AppState, auth: dict | None) -> dict[str, Any]:
    rows = state.gallery.list_enrollments()
    allowed = library_limited_ids(state, auth)
    if allowed is not None:
        rows = [row for row in rows if row["id"] in allowed]
    quality = state.gallery.evaluate_many(rows)
    by_type: dict[str, int] = {}
    attention: list[dict[str, Any]] = []
    ready_count = 0
    for row in rows:
        by_type[row["type"]] = by_type.get(row["type"], 0) + 1
        info = quality.get(row["id"])
        usable = bool(
            row.get("enabled", True)
            and info
            and getattr(info, "usable", False)
            and not int(row.get("outdated_sample_count") or 0)
        )
        if usable:
            ready_count += 1
        if _needs_attention(row, info):
            attention.append(
                {
                    "id": row["id"],
                    "label": row["label"],
                    "type": row["type"],
                    "sample_count": row.get("sample_count") or 0,
                    "issues": _quality_issues(info),
                }
            )
    return {
        "enrollment_count": len(rows),
        "ready_count": ready_count,
        "by_type": by_type,
        "attention": attention[:12],
        "attention_count": len(attention),
    }


def _integrations_snapshot(state: AppState) -> dict[str, Any]:
    wyoming = wyoming_settings_out(state)
    mqtt = mqtt_settings_out(state)
    webhooks = state.webhooks.list_all()
    return {
        "wyoming": {
            "enabled": wyoming["enabled"],
            "uri": wyoming["uri"],
            "upstream_uri": wyoming["upstream_uri"],
            "home_assistant_url": wyoming["home_assistant_url"],
            "min_confidence": wyoming["min_confidence"],
            "require_speaker_match": wyoming["require_speaker_match"],
            "tag_speaker": wyoming["tag_speaker"],
            "available": wyoming["available"],
            "upstream_ready": wyoming["upstream_ready"],
            "listen_error": wyoming["listen_error"],
            "ports_conflict": wyoming["ports_conflict"],
            "zeroconf_enabled": wyoming["zeroconf_enabled"],
            "discovery": wyoming.get("discovery"),
        },
        "mqtt": {
            "enabled": mqtt["enabled"],
            "host": mqtt["host"],
            "port": mqtt["port"],
            "topic_prefix": mqtt["topic_prefix"],
            "username": mqtt["username"],
            "password_set": mqtt["password_set"],
            "connected": mqtt["connected"],
            "last_error": mqtt["last_error"],
            "use_tls": mqtt["use_tls"],
        },
        "webhooks": [
            {"id": item["id"], "name": item.get("name") or "", "url": item["url"]}
            for item in webhooks
        ],
        "webhook_count": len(webhooks),
    }


def _add(
    recommendations: list[dict[str, Any]],
    *,
    rec_id: str,
    priority: int,
    title: str,
    detail: str,
    required_scope: str,
    mcp_tool: str | None = None,
    mcp_args: dict[str, Any] | None = None,
) -> None:
    recommendations.append(
        {
            "id": rec_id,
            "priority": priority,
            "title": title,
            "detail": detail,
            "required_scope": required_scope,
            "mcp_tool": mcp_tool,
            "mcp_args": mcp_args or {},
        }
    )


def _recommendations(
    *,
    hardware: dict[str, Any],
    models: dict[str, Any],
    library: dict[str, Any],
    integrations: dict[str, Any],
    inference_backend: str,
    models_ready: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    checklist: list[dict[str, Any]] = []
    recommendations: list[dict[str, Any]] = []

    missing = models["missing_suggested_keys"]
    if inference_backend == "heuristic" or not models_ready or missing:
        status = "todo"
        summary = "Suggested recognition models are not ready yet."
        if missing:
            _add(
                recommendations,
                rec_id="download-models",
                priority=1,
                title="Download the suggested models",
                detail=(
                    "This machine is missing "
                    + ", ".join(missing)
                    + ". Download them, then wait until health reports ready."
                ),
                required_scope="admin",
                mcp_tool="download_models",
                mcp_args={"keys": missing},
            )
        elif inference_backend == "heuristic":
            _add(
                recommendations,
                rec_id="enable-onnx",
                priority=1,
                title="Turn on ONNX inference",
                detail=(
                    "The server is using heuristic matching. Switch inference to auto or onnx "
                    "after models are on disk."
                ),
                required_scope="admin",
                mcp_tool="update_settings",
                mcp_args={"inference_backend": "auto"},
            )
        else:
            _add(
                recommendations,
                rec_id="wait-models",
                priority=1,
                title="Wait for models to finish loading",
                detail="Health is not ready yet. Retry get_setup after GET /health/ready succeeds.",
                required_scope="read",
                mcp_tool="get_health",
            )
    else:
        status = "ok"
        summary = "Suggested models are on disk and inference is ready."
    checklist.append({"id": "models", "status": status, "summary": summary})

    if models["inactive_suggested"]:
        first = models["inactive_suggested"][0]
        checklist.append(
            {
                "id": "active-models",
                "status": "warn",
                "summary": "A suggested model is downloaded but not the one in use.",
            }
        )
        _add(
            recommendations,
            rec_id="activate-suggested",
            priority=2,
            title="Use the suggested model for this hardware",
            detail=(
                f"{first['label']} is on disk for {first['category']} but is not active."
            ),
            required_scope="admin",
            mcp_tool="set_active_model",
            mcp_args={"category": first["category"], "key": first["key"]},
        )
    else:
        checklist.append(
            {
                "id": "active-models",
                "status": "ok",
                "summary": (
                    "Each category is using its suggested model, or no better file is on disk."
                ),
            }
        )

    if models["reenroll"]:
        total = sum(item["count"] for item in models["reenroll"])
        checklist.append(
            {
                "id": "reenroll",
                "status": "warn",
                "summary": f"{total} sample(s) were stored with a different model version.",
            }
        )
        _add(
            recommendations,
            rec_id="reenroll-samples",
            priority=2,
            title="Add fresh samples after the model change",
            detail=(
                "Open each affected profile and add new photos or audio so matching uses "
                "the current model."
            ),
            required_scope="enroll",
            mcp_tool="list_enrollments",
        )
    else:
        checklist.append(
            {
                "id": "reenroll",
                "status": "ok",
                "summary": "Stored samples match the models currently in use.",
            }
        )

    if library["enrollment_count"] == 0:
        checklist.append(
            {
                "id": "library",
                "status": "todo",
                "summary": "The library is empty.",
            }
        )
        _add(
            recommendations,
            rec_id="enroll-first",
            priority=3,
            title="Add the first person, pet, object, or sound",
            detail="Create a profile from local audio, photos, or a short video.",
            required_scope="enroll",
            mcp_tool="enroll_from_paths",
        )
    elif library["attention_count"]:
        checklist.append(
            {
                "id": "library",
                "status": "warn",
                "summary": f"{library['attention_count']} profile(s) need more or better samples.",
            }
        )
        first = library["attention"][0]
        _add(
            recommendations,
            rec_id="improve-samples",
            priority=3,
            title=f"Improve samples for {first['label']}",
            detail="Add clearer photos or audio, then evaluate the profile again.",
            required_scope="enroll",
            mcp_tool="add_samples",
            mcp_args={"enrollment_id": first["id"]},
        )
    else:
        checklist.append(
            {
                "id": "library",
                "status": "ok",
                "summary": f"{library['ready_count']} profile(s) are ready to match.",
            }
        )

    wyoming = integrations["wyoming"]
    if not wyoming["enabled"]:
        checklist.append(
            {
                "id": "wyoming",
                "status": "optional",
                "summary": (
                    "Wyoming is off. Turn it on to use this server with Home Assistant Assist."
                ),
            }
        )
        _add(
            recommendations,
            rec_id="enable-wyoming",
            priority=4,
            title="Connect Home Assistant Assist",
            detail=(
                "Discover Wyoming or Home Assistant on the LAN, then enable Wyoming and set "
                "the upstream speech-to-text URI."
            ),
            required_scope="admin",
            mcp_tool="discover_integrations",
        )
    elif wyoming["listen_error"] or wyoming["ports_conflict"] or not wyoming["upstream_ready"]:
        checklist.append(
            {
                "id": "wyoming",
                "status": "warn",
                "summary": (
                    "Wyoming is on, but the listener or upstream speech-to-text is not ready."
                ),
            }
        )
        _add(
            recommendations,
            rec_id="fix-wyoming",
            priority=2,
            title="Fix the Wyoming connection",
            detail=wyoming["listen_error"]
            or "Check the listen URI, upstream speech-to-text URI, and Home Assistant URL.",
            required_scope="read",
            mcp_tool="get_integrations",
        )
    else:
        checklist.append(
            {
                "id": "wyoming",
                "status": "ok",
                "summary": "Wyoming is listening and the upstream speech-to-text is reachable.",
            }
        )

    mqtt = integrations["mqtt"]
    if not mqtt["enabled"]:
        checklist.append(
            {
                "id": "mqtt",
                "status": "optional",
                "summary": (
                    "MQTT is off. Turn it on if Home Assistant should receive recognition events."
                ),
            }
        )
    elif mqtt["last_error"] or not mqtt["connected"]:
        checklist.append(
            {
                "id": "mqtt",
                "status": "warn",
                "summary": "MQTT is on but not connected.",
            }
        )
        _add(
            recommendations,
            rec_id="fix-mqtt",
            priority=3,
            title="Fix the MQTT broker connection",
            detail=mqtt["last_error"] or "Test the broker host, port, and credentials.",
            required_scope="admin",
            mcp_tool="test_mqtt",
        )
    else:
        checklist.append(
            {
                "id": "mqtt",
                "status": "ok",
                "summary": "MQTT is connected.",
            }
        )

    providers = hardware.get("available_providers") or []
    accelerator = hardware.get("accelerator") or "cpu"
    if "CUDAExecutionProvider" in providers and accelerator == "cpu":
        checklist.append(
            {
                "id": "accelerator",
                "status": "optional",
                "summary": "CUDA is available on this machine, but this process is using the CPU.",
            }
        )
        _add(
            recommendations,
            rec_id="use-cuda-image",
            priority=5,
            title="Use the CUDA image if this host has an NVIDIA GPU",
            detail=(
                "The default image stays on CPU. The optional CUDA image can use the GPU "
                "when the container runtime exposes it."
            ),
            required_scope="read",
            mcp_tool="get_setup",
        )
    else:
        checklist.append(
            {
                "id": "accelerator",
                "status": "ok",
                "summary": f"Inference is using {accelerator}.",
            }
        )

    recommendations.sort(key=lambda item: (item["priority"], item["id"]))
    return checklist, recommendations


def build_setup_status(state: AppState, auth: dict | None) -> dict[str, Any]:
    hardware = state.hardware_info()
    loaded = state.pool.list_models()
    models_ready = bool(state.pool.models_loaded) and (
        "heuristic" not in loaded or len(loaded) > 1
    )
    models = _model_snapshot(state)
    library = _library_snapshot(state, auth)
    integrations = _integrations_snapshot(state)
    checklist, recommendations = _recommendations(
        hardware=hardware,
        models=models,
        library=library,
        integrations=integrations,
        inference_backend=state.inference_policy.backend,
        models_ready=models_ready,
    )
    blocking = {"models", "library", "wyoming", "mqtt", "reenroll", "active-models"}
    ready = all(
        item["status"] in {"ok", "optional"}
        for item in checklist
        if item["id"] in blocking
    )
    return {
        "ready": ready,
        "hardware": hardware,
        "inference": state.inference_policy.status(),
        "models_ready": models_ready,
        "loaded_models": loaded,
        "models": models,
        "library": library,
        "integrations": integrations,
        "recognition": {
            "default_min_confidence": state.default_min_confidence,
            "default_return_unknown": state.default_return_unknown,
            "default_include_sound_events": state.default_include_sound_events,
            "model_idle_unload_minutes": state.settings.model_idle_unload_minutes,
            "maintenance_mode": state.maintenance_mode,
            "inference_backend": state.inference_policy.backend,
        },
        "checklist": checklist,
        "recommendations": recommendations,
        "next_steps": [item["title"] for item in recommendations[:3]],
    }
