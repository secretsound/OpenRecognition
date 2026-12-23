"""Pick ONNX Runtime execution providers for this machine."""

from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)

try:
    import onnxruntime as ort
except ImportError:
    ort = None  # type: ignore

# Prefer a discrete GPU, then OpenVINO, then CPU. CUDA/OpenVINO only appear
# when the matching onnxruntime build is installed.
_AUTO_ORDER = (
    "CUDAExecutionProvider",
    "OpenVINOExecutionProvider",
    "CPUExecutionProvider",
)

_ALIASES = {
    "cpu": "CPUExecutionProvider",
    "cuda": "CUDAExecutionProvider",
    "gpu": "CUDAExecutionProvider",
    "openvino": "OpenVINOExecutionProvider",
}


def available_providers() -> list[str]:
    if ort is None:
        return []
    try:
        return list(ort.get_available_providers())
    except Exception:
        logger.exception("Could not list ONNX Runtime providers")
        return []


def _requested_providers() -> list[str] | None:
    raw = (os.environ.get("OPENRECOGNITION_ORT_PROVIDERS") or "").strip()
    if not raw or raw.lower() in {"auto", "default"}:
        return None
    chosen: list[str] = []
    for part in raw.split(","):
        token = part.strip()
        if not token:
            continue
        name = _ALIASES.get(token.lower(), token)
        if name not in chosen:
            chosen.append(name)
    return chosen or None


def select_execution_providers(available: list[str] | None = None) -> list[str]:
    """Return providers to try, always ending with CPU when it exists."""
    present = list(available) if available is not None else available_providers()
    present_set = set(present)
    requested = _requested_providers()
    if requested is None:
        ordered = [name for name in _AUTO_ORDER if name in present_set]
    else:
        ordered = [name for name in requested if name in present_set]
        missing = [name for name in requested if name not in present_set]
        if missing:
            logger.warning(
                "Requested ONNX providers are not available: %s",
                ", ".join(missing),
            )
    if "CPUExecutionProvider" in present_set and "CPUExecutionProvider" not in ordered:
        ordered.append("CPUExecutionProvider")
    if not ordered and present:
        ordered = [present[0]]
    if not ordered:
        ordered = ["CPUExecutionProvider"]
    return ordered


def accelerator_name(providers: list[str] | None = None) -> str:
    names = providers if providers is not None else select_execution_providers()
    if names and names[0] == "CUDAExecutionProvider":
        return "cuda"
    if names and names[0] == "OpenVINOExecutionProvider":
        return "openvino"
    return "cpu"


def provider_status() -> dict[str, Any]:
    available = available_providers()
    selected = select_execution_providers(available)
    return {
        "available": available,
        "selected": selected,
        "accelerator": accelerator_name(selected),
    }
