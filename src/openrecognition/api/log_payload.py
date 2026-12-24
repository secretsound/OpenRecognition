"""Recognition log responses with recent-media flags."""

from __future__ import annotations

from typing import Any

from openrecognition.app_state import AppState
from openrecognition.models.schemas import RecognitionLogOut


def recognition_log_out(state: AppState, row: dict[str, Any]) -> RecognitionLogOut:
    payload = dict(row)
    request_id = payload.get("request_id")
    payload["media_available"] = bool(request_id and state.recent_media.has(str(request_id)))
    return RecognitionLogOut(**payload)
