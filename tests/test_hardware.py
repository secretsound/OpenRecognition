"""Container CPU limits, thread defaults, and Pi idle unload."""

from openrecognition.hardware import (
    PI_IDLE_UNLOAD_MINUTES,
    automatic_threads,
    cpu_count,
    default_idle_unload_minutes,
    detect_hardware,
    idle_unload_is_explicit,
    parse_cpu_max,
    parse_cpuset,
)


def test_parse_cpu_max_unlimited_and_quota():
    assert parse_cpu_max("max 100000") is None
    assert parse_cpu_max("200000 100000") == 2
    assert parse_cpu_max("150000 100000") == 2
    assert parse_cpu_max("50000 100000") == 1
    assert parse_cpu_max("") is None


def test_parse_cpuset_counts_ranges():
    assert parse_cpuset("0-3") == 4
    assert parse_cpuset("0-3,8") == 5
    assert parse_cpuset("2") == 1
    assert parse_cpuset("") is None
    assert parse_cpuset("3-1") is None


def test_cpu_count_honors_cgroup_quota(monkeypatch):
    monkeypatch.setattr("openrecognition.hardware.os.cpu_count", lambda: 16)
    monkeypatch.setattr("openrecognition.hardware._cgroup_cpu_quota", lambda: 2)
    monkeypatch.setattr("openrecognition.hardware._cpuset_count", lambda: None)
    monkeypatch.setattr("openrecognition.hardware._affinity_count", lambda: 16)
    assert cpu_count() == 2
    assert automatic_threads() == 2


def test_detect_hardware_uses_limited_cpu_count(monkeypatch):
    monkeypatch.setattr("openrecognition.hardware.platform.machine", lambda: "x86_64")
    monkeypatch.setattr("openrecognition.hardware._memory_mb", lambda: 12 * 1024)
    monkeypatch.setattr("openrecognition.hardware.cpu_count", lambda: 2)
    detected = detect_hardware()
    assert detected["cpu_count"] == 2
    assert detected["tier"] == "mini"


def test_pi_idle_unload_default_unless_explicit():
    assert default_idle_unload_minutes("pi", 0, explicit=False) == PI_IDLE_UNLOAD_MINUTES
    assert default_idle_unload_minutes("pi", 0, explicit=True) == 0
    assert default_idle_unload_minutes("desktop", 0, explicit=False) == 0
    assert default_idle_unload_minutes("mini", 15, explicit=False) == 15


def test_idle_unload_explicit_from_env_or_saved(monkeypatch):
    monkeypatch.delenv("OPENRECOGNITION_MODEL_IDLE_UNLOAD_MINUTES", raising=False)
    assert idle_unload_is_explicit({}) is False
    assert idle_unload_is_explicit({"model_idle_unload_minutes": 0}) is True
    monkeypatch.setenv("OPENRECOGNITION_MODEL_IDLE_UNLOAD_MINUTES", "0")
    assert idle_unload_is_explicit({}) is True
