"""What this machine can comfortably run, and the thread count that follows."""

from __future__ import annotations

import math
import os
import platform
from pathlib import Path

TIER_LABELS = {
    "pi": "Raspberry Pi",
    "mini": "Mini PC",
    "desktop": "Desktop",
    "server": "Server",
}
TIER_RANK = {"pi": 0, "mini": 1, "desktop": 2, "server": 3}

# Pi-class machines reclaim unused ONNX sessions unless the operator set a value.
PI_IDLE_UNLOAD_MINUTES = 10


def _memory_mb() -> int:
    """Physical memory, or the container limit when that is smaller."""
    limit: int | None = None
    for path in (
        Path("/sys/fs/cgroup/memory.max"),
        Path("/sys/fs/cgroup/memory/memory.limit_in_bytes"),
    ):
        try:
            text = path.read_text().strip()
        except OSError:
            continue
        if not text or text == "max":
            continue
        try:
            value = int(text)
        except ValueError:
            continue
        if value <= 0 or value >= 1 << 60:
            continue
        limit = value // (1024 * 1024)
        break
    total: int | None = None
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                total = int(line.split()[1]) // 1024
                break
    except OSError:
        pass
    if limit and total:
        return min(limit, total)
    return limit or total or 0


def parse_cpu_max(text: str) -> int | None:
    """Convert a cgroup cpu.max / quota pair into a whole CPU count."""
    parts = text.split()
    if not parts or parts[0] == "max":
        return None
    try:
        quota = int(parts[0])
        period = int(parts[1]) if len(parts) > 1 else 100_000
    except ValueError:
        return None
    if quota <= 0 or period <= 0:
        return None
    return max(1, math.ceil(quota / period))


def parse_cpuset(text: str) -> int | None:
    """Count CPUs in a cpuset list such as ``0-3,8``."""
    spec = text.strip()
    if not spec:
        return None
    count = 0
    try:
        for part in spec.split(","):
            token = part.strip()
            if not token:
                continue
            if "-" in token:
                start_s, end_s = token.split("-", 1)
                start, end = int(start_s), int(end_s)
                if end < start:
                    return None
                count += end - start + 1
            else:
                int(token)
                count += 1
    except ValueError:
        return None
    return count or None


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text().strip()
    except OSError:
        return None


def _cgroup_cpu_quota() -> int | None:
    cpu_max = _read_text(Path("/sys/fs/cgroup/cpu.max"))
    if cpu_max:
        parsed = parse_cpu_max(cpu_max)
        if parsed is not None:
            return parsed
    quota_text = _read_text(Path("/sys/fs/cgroup/cpu/cpu.cfs_quota_us"))
    period_text = _read_text(Path("/sys/fs/cgroup/cpu/cpu.cfs_period_us"))
    if quota_text and period_text:
        return parse_cpu_max(f"{quota_text} {period_text}")
    return None


def _cpuset_count() -> int | None:
    for path in (
        Path("/sys/fs/cgroup/cpuset.cpus.effective"),
        Path("/sys/fs/cgroup/cpuset.cpus"),
        Path("/sys/fs/cgroup/cpuset/cpuset.cpus"),
    ):
        text = _read_text(path)
        if text:
            parsed = parse_cpuset(text)
            if parsed is not None:
                return parsed
    return None


def _affinity_count() -> int | None:
    getter = getattr(os, "sched_getaffinity", None)
    if getter is None:
        return None
    try:
        return len(getter(0)) or None
    except OSError:
        return None


def cpu_count() -> int:
    """CPUs this process can use, including a container quota or cpuset."""
    limits = [os.cpu_count() or 1]
    for value in (_cgroup_cpu_quota(), _cpuset_count(), _affinity_count()):
        if value:
            limits.append(value)
    return max(1, min(limits))


def detect_hardware() -> dict:
    from openrecognition.inference.providers import provider_status

    cores = cpu_count()
    memory_mb = _memory_mb()
    arch = platform.machine() or ""
    arm = arch.lower() in {"aarch64", "arm64", "armv7l"}
    if memory_mb and memory_mb <= 6 * 1024:
        tier = "pi"
    elif arm and cores <= 4 and (not memory_mb or memory_mb <= 8 * 1024):
        tier = "pi"
    elif memory_mb and memory_mb <= 16 * 1024:
        tier = "mini"
    elif not memory_mb and cores <= 4:
        tier = "pi"
    elif memory_mb and memory_mb > 32 * 1024:
        tier = "server"
    elif cores >= 16 and memory_mb and memory_mb >= 24 * 1024:
        tier = "server"
    else:
        tier = "desktop"
    providers = provider_status()
    return {
        "tier": tier,
        "cpu_count": cores,
        "memory_mb": memory_mb,
        "arch": arch,
        "execution_providers": providers["selected"],
        "available_providers": providers["available"],
        "accelerator": providers["accelerator"],
    }


def automatic_threads(count: int | None = None) -> int:
    cores = count if count is not None else cpu_count()
    return max(1, min(4, cores))


def default_idle_unload_minutes(tier: str, configured: int, *, explicit: bool) -> int:
    """Keep models loaded, except on Pi-class machines with no saved choice."""
    if explicit or configured > 0:
        return max(0, int(configured))
    if tier == "pi":
        return PI_IDLE_UNLOAD_MINUTES
    return 0


def idle_unload_is_explicit(saved: dict | None = None) -> bool:
    if "OPENRECOGNITION_MODEL_IDLE_UNLOAD_MINUTES" in os.environ:
        return True
    return bool(saved) and "model_idle_unload_minutes" in saved


def tier_label(tier: str) -> str:
    return TIER_LABELS.get(tier, tier)
