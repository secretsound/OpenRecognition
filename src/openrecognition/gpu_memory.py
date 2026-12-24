"""NVIDIA GPU memory totals and a loaded / idle / other / free split."""

from __future__ import annotations

import csv
import ctypes
import logging
import os
import shutil
import subprocess
import time
from io import StringIO
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# A resident model that has not run in this window counts as idle.
IDLE_AFTER_SECONDS = 5 * 60
_SMI_TIMEOUT = 2.0
_NVML_SUCCESS = 0
_NVML_VALUE_NOT_AVAILABLE = 0xFFFFFFFFFFFFFFFF


def gpu_memory_status(state: Any) -> dict[str, Any]:
    """Return GPU occupancy for the Models page. Empty when no NVIDIA GPU is visible."""
    devices = read_gpu_devices()
    accelerator = "cpu"
    try:
        accelerator = str(state.hardware_info().get("accelerator") or "cpu")
    except Exception:  # noqa: BLE001
        logger.debug("Could not read accelerator for GPU memory", exc_info=True)
    if not devices:
        return {
            "available": False,
            "accelerator": accelerator,
            "idle_after_seconds": IDLE_AFTER_SECONDS,
            "devices": [],
        }

    sessions = _gpu_sessions(state)
    processes = read_gpu_processes()
    now = time.time()
    payload_devices = []
    for device in devices:
        process_mb = _process_memory_mb(device, processes, accelerator, sessions)
        payload_devices.append(
            _split_device(device, sessions, process_mb, now, accelerator)
        )
    return {
        "available": True,
        "accelerator": accelerator,
        "idle_after_seconds": IDLE_AFTER_SECONDS,
        "devices": payload_devices,
    }


def read_gpu_devices() -> list[dict[str, Any]]:
    rows = _smi_devices()
    if rows:
        return rows
    return _nvml_devices()


def read_gpu_processes() -> list[dict[str, Any]]:
    rows = _smi_processes()
    if rows is not None:
        return rows
    return _nvml_processes()


def parse_smi_devices(text: str) -> list[dict[str, Any]]:
    devices: list[dict[str, Any]] = []
    for row in csv.reader(StringIO(text)):
        if len(row) < 6:
            continue
        try:
            devices.append(
                {
                    "index": int(row[0].strip()),
                    "uuid": row[1].strip(),
                    "name": row[2].strip(),
                    "total_mb": _as_mb(row[3]),
                    "used_mb": _as_mb(row[4]),
                    "free_mb": _as_mb(row[5]),
                }
            )
        except ValueError:
            continue
    return devices


def parse_smi_processes(text: str) -> list[dict[str, Any]]:
    processes: list[dict[str, Any]] = []
    for row in csv.reader(StringIO(text)):
        if len(row) < 3:
            continue
        uuid = ""
        name = ""
        pid_s = row[0]
        mem_s = row[2] if len(row) >= 4 else row[-1]
        if len(row) >= 4:
            uuid = row[0].strip()
            pid_s = row[1]
            name = row[2].strip()
            mem_s = row[3]
        elif len(row) == 3:
            pid_s, name, mem_s = row[0], row[1].strip(), row[2]
        try:
            pid = int(str(pid_s).strip())
        except ValueError:
            continue
        used = _as_mb(mem_s)
        if used is None:
            continue
        processes.append({"uuid": uuid, "pid": pid, "name": name, "used_mb": used})
    return processes


def _split_device(
    device: dict[str, Any],
    sessions: list[dict[str, Any]],
    process_mb: int | None,
    now: float,
    accelerator: str,
) -> dict[str, Any]:
    total = int(device["total_mb"] or 0)
    used = int(device["used_mb"] or 0)
    free = int(device["free_mb"] if device.get("free_mb") is not None else max(0, total - used))
    gpu_sessions = [row for row in sessions if row.get("on_gpu")]
    measured = process_mb is not None
    own = int(process_mb or 0)

    models: list[dict[str, Any]] = []
    loaded_mb = 0
    idle_mb = 0
    if own > 0 and gpu_sessions:
        models = _share_memory(gpu_sessions, own, now)
        loaded_mb = sum(row["memory_mb"] for row in models if not row["idle"])
        idle_mb = sum(row["memory_mb"] for row in models if row["idle"])
        own_other = max(0, own - loaded_mb - idle_mb)
    elif own > 0:
        own_other = own
    elif gpu_sessions and accelerator == "cuda":
        # Driver totals are visible, but this process could not be matched.
        models = _estimate_shares(gpu_sessions, now)
        loaded_mb = sum(row["memory_mb"] for row in models if not row["idle"])
        idle_mb = sum(row["memory_mb"] for row in models if row["idle"])
        own_other = 0
        measured = False
    else:
        own_other = 0
        models = [
            {
                "name": row["name"],
                "label": row["label"],
                "memory_mb": 0,
                "idle": _is_idle(row, now),
            }
            for row in gpu_sessions
        ]

    # Driver free space is the unused pool. Reserved memory stays out of Free
    # and is counted with Other so the four parts still fill the bar.
    free_mb = max(0, min(free, total)) if total else max(0, free)
    if total:
        other_mb = max(0, total - loaded_mb - idle_mb - free_mb)
    else:
        other_mb = max(0, used - loaded_mb - idle_mb)
    other_mb = max(other_mb, own_other)
    assigned = loaded_mb + idle_mb + other_mb + free_mb
    if total and assigned > total:
        overflow = assigned - total
        if other_mb >= overflow:
            other_mb -= overflow
        else:
            free_mb = max(0, free_mb - (overflow - other_mb))
            other_mb = 0
    return {
        "index": device["index"],
        "name": device["name"],
        "total_mb": total,
        "used_mb": used,
        "free_mb": free_mb,
        "loaded_mb": loaded_mb,
        "idle_mb": idle_mb,
        "other_mb": other_mb,
        "process_mb": own,
        "measured": measured,
        "models": models,
    }


def _share_memory(
    sessions: list[dict[str, Any]], process_mb: int, now: float
) -> list[dict[str, Any]]:
    weights = [max(1, int(row.get("memory_mb") or 0)) for row in sessions]
    total_weight = sum(weights) or len(sessions)
    shares: list[dict[str, Any]] = []
    assigned = 0
    for index, row in enumerate(sessions):
        if index == len(sessions) - 1:
            mb = max(0, process_mb - assigned)
        else:
            mb = int(round(process_mb * weights[index] / total_weight))
            assigned += mb
        shares.append(
            {
                "name": row["name"],
                "label": row["label"],
                "memory_mb": mb,
                "idle": _is_idle(row, now),
            }
        )
    return shares


def _estimate_shares(sessions: list[dict[str, Any]], now: float) -> list[dict[str, Any]]:
    return [
        {
            "name": row["name"],
            "label": row["label"],
            "memory_mb": max(0, int(row.get("memory_mb") or 0)),
            "idle": _is_idle(row, now),
        }
        for row in sessions
    ]


def _is_idle(row: dict[str, Any], now: float) -> bool:
    last_used = float(row.get("last_used") or 0)
    if last_used <= 0:
        return True
    return (now - last_used) >= IDLE_AFTER_SECONDS


def _gpu_sessions(state: Any) -> list[dict[str, Any]]:
    catalog = _catalog_lookup(state)
    accelerator = "cpu"
    try:
        accelerator = str(state.hardware_info().get("accelerator") or "cpu")
    except Exception:  # noqa: BLE001
        pass
    rows: list[dict[str, Any]] = []
    try:
        activity = state.pool.session_activity()
    except Exception:  # noqa: BLE001
        logger.debug("Could not list loaded sessions for GPU memory", exc_info=True)
        return rows
    for item in activity:
        providers = [str(name) for name in item.get("providers") or []]
        on_gpu = any("CUDA" in name for name in providers) or (
            not providers and accelerator == "cuda"
        )
        meta = catalog.get(str(item.get("filename") or "")) or catalog.get(
            str(item.get("slot") or "")
        )
        label = (meta or {}).get("label") or str(item.get("filename") or item.get("name"))
        memory_mb = int((meta or {}).get("memory_mb") or 0)
        rows.append(
            {
                "name": item.get("name"),
                "label": label,
                "filename": item.get("filename"),
                "memory_mb": memory_mb,
                "last_used": item.get("last_used") or 0,
                "on_gpu": on_gpu,
            }
        )
    return rows


def _catalog_lookup(state: Any) -> dict[str, dict[str, Any]]:
    lookup: dict[str, dict[str, Any]] = {}
    try:
        from openrecognition.gallery.model_registry import list_records
        from openrecognition.models_download import guide_for

        records = list_records(state.db)
    except Exception:  # noqa: BLE001
        return lookup
    for record in records:
        guide = guide_for(record.key)
        meta = {
            "label": record.label or record.key,
            "memory_mb": guide.memory_mb if guide else 0,
        }
        lookup[record.key] = meta
        lookup[record.filename] = meta
    return lookup


def _process_memory_mb(
    device: dict[str, Any],
    processes: list[dict[str, Any]],
    accelerator: str,
    sessions: list[dict[str, Any]],
) -> int | None:
    uuid = str(device.get("uuid") or "")
    matched = [
        row
        for row in processes
        if (not uuid or not row.get("uuid") or row.get("uuid") == uuid)
    ]
    ours = _our_pids()
    own = [
        row
        for row in matched
        if int(row.get("pid") or 0) in ours or _looks_like_this_process(row.get("name"))
    ]
    if own:
        return sum(int(row.get("used_mb") or 0) for row in own)
    gpu_sessions = [row for row in sessions if row.get("on_gpu")]
    if accelerator == "cuda" and gpu_sessions and len(matched) == 1:
        return int(matched[0].get("used_mb") or 0)
    if not matched:
        return 0
    return None


def _looks_like_this_process(name: Any) -> bool:
    text = str(name or "").lower()
    return any(token in text for token in ("openrecognition", "uvicorn"))


def _our_pids() -> set[int]:
    pid = os.getpid()
    pids = {pid}
    try:
        for entry in Path("/proc").iterdir():
            if not entry.name.isdigit():
                continue
            try:
                stat = (entry / "stat").read_text()
            except OSError:
                continue
            close = stat.rfind(")")
            fields = stat[close + 2 :].split()
            if len(fields) >= 2 and int(fields[1]) == pid:
                pids.add(int(entry.name))
    except (OSError, ValueError):
        pass
    return pids


def _as_mb(value: Any) -> int | None:
    text = str(value).strip().replace("MiB", "").replace("MB", "").strip()
    if not text or text.upper() in {"N/A", "[N/A]", "NA"}:
        return None
    try:
        return max(0, int(float(text)))
    except ValueError:
        return None


def _smi_devices() -> list[dict[str, Any]]:
    text = _run_smi(
        [
            "--query-gpu=index,uuid,name,memory.total,memory.used,memory.free",
            "--format=csv,noheader,nounits",
        ]
    )
    if not text:
        return []
    return parse_smi_devices(text)


def _smi_processes() -> list[dict[str, Any]] | None:
    if shutil.which("nvidia-smi") is None:
        return None
    text = _run_smi(
        [
            "--query-compute-apps=gpu_uuid,pid,process_name,used_gpu_memory",
            "--format=csv,noheader,nounits",
        ]
    )
    if text is None:
        # Older drivers may not know gpu_uuid on compute apps.
        text = _run_smi(
            [
                "--query-compute-apps=pid,process_name,used_gpu_memory",
                "--format=csv,noheader,nounits",
            ]
        )
        if text is None:
            return None
    return parse_smi_processes(text)


def _run_smi(args: list[str]) -> str | None:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        proc = subprocess.run(
            [exe, *args],
            capture_output=True,
            text=True,
            timeout=_SMI_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        logger.debug("nvidia-smi failed", exc_info=True)
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout


class _NvmlMemory(ctypes.Structure):
    _fields_ = [
        ("total", ctypes.c_ulonglong),
        ("free", ctypes.c_ulonglong),
        ("used", ctypes.c_ulonglong),
    ]


class _NvmlProcess(ctypes.Structure):
    _fields_ = [
        ("pid", ctypes.c_uint),
        ("usedGpuMemory", ctypes.c_ulonglong),
        ("gpuInstanceId", ctypes.c_uint),
        ("computeInstanceId", ctypes.c_uint),
    ]


def _nvml_lib() -> Any | None:
    for name in ("libnvidia-ml.so.1", "libnvidia-ml.so", "nvml.dll"):
        try:
            lib = ctypes.CDLL(name)
        except OSError:
            continue
        init = getattr(lib, "nvmlInit_v2", None) or getattr(lib, "nvmlInit", None)
        if init is None:
            continue
        try:
            if init() != _NVML_SUCCESS:
                continue
        except Exception:  # noqa: BLE001
            continue
        return lib
    return None


def _nvml_devices() -> list[dict[str, Any]]:
    lib = _nvml_lib()
    if lib is None:
        return []
    count = ctypes.c_uint()
    getter = getattr(lib, "nvmlDeviceGetCount_v2", None) or getattr(
        lib, "nvmlDeviceGetCount", None
    )
    if getter is None or getter(ctypes.byref(count)) != _NVML_SUCCESS:
        return []
    devices: list[dict[str, Any]] = []
    handle_fn = getattr(lib, "nvmlDeviceGetHandleByIndex_v2", None) or getattr(
        lib, "nvmlDeviceGetHandleByIndex", None
    )
    if handle_fn is None:
        return []
    for index in range(count.value):
        handle = ctypes.c_void_p()
        if handle_fn(index, ctypes.byref(handle)) != _NVML_SUCCESS:
            continue
        name_buf = ctypes.create_string_buffer(96)
        uuid_buf = ctypes.create_string_buffer(96)
        name = f"GPU {index}"
        uuid = ""
        if getattr(lib, "nvmlDeviceGetName", None) and lib.nvmlDeviceGetName(
            handle, name_buf, 96
        ) == _NVML_SUCCESS:
            name = name_buf.value.decode("utf-8", "replace")
        if getattr(lib, "nvmlDeviceGetUUID", None) and lib.nvmlDeviceGetUUID(
            handle, uuid_buf, 96
        ) == _NVML_SUCCESS:
            uuid = uuid_buf.value.decode("utf-8", "replace")
        memory = _NvmlMemory()
        if lib.nvmlDeviceGetMemoryInfo(handle, ctypes.byref(memory)) != _NVML_SUCCESS:
            continue
        devices.append(
            {
                "index": index,
                "uuid": uuid,
                "name": name,
                "total_mb": int(memory.total // (1024 * 1024)),
                "used_mb": int(memory.used // (1024 * 1024)),
                "free_mb": int(memory.free // (1024 * 1024)),
            }
        )
    return devices


def _nvml_processes() -> list[dict[str, Any]]:
    lib = _nvml_lib()
    if lib is None:
        return []
    devices = _nvml_devices()
    handle_fn = getattr(lib, "nvmlDeviceGetHandleByIndex_v2", None) or getattr(
        lib, "nvmlDeviceGetHandleByIndex", None
    )
    proc_fn = getattr(lib, "nvmlDeviceGetComputeRunningProcesses_v3", None) or getattr(
        lib, "nvmlDeviceGetComputeRunningProcesses_v2", None
    ) or getattr(lib, "nvmlDeviceGetComputeRunningProcesses", None)
    if handle_fn is None or proc_fn is None:
        return []
    processes: list[dict[str, Any]] = []
    for device in devices:
        handle = ctypes.c_void_p()
        if handle_fn(int(device["index"]), ctypes.byref(handle)) != _NVML_SUCCESS:
            continue
        count = ctypes.c_uint(0)
        proc_fn(handle, ctypes.byref(count), None)
        if count.value <= 0:
            continue
        array = (_NvmlProcess * count.value)()
        if proc_fn(handle, ctypes.byref(count), array) != _NVML_SUCCESS:
            continue
        for item in array[: count.value]:
            used = int(item.usedGpuMemory)
            if used >= _NVML_VALUE_NOT_AVAILABLE:
                continue
            processes.append(
                {
                    "uuid": device.get("uuid") or "",
                    "pid": int(item.pid),
                    "used_mb": used // (1024 * 1024),
                }
            )
    return processes
