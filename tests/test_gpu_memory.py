"""GPU memory parsing and the loaded / idle / other / free split."""

from openrecognition.gpu_memory import (
    gpu_memory_status,
    parse_smi_devices,
    parse_smi_processes,
)

DEVICES = """0, GPU-aaa, NVIDIA GeForce RTX 5070 Laptop GPU, 8151, 2415, 5736
"""

PROCESSES = """GPU-aaa, 4242, python, 1800
GPU-aaa, 99, other-app, 400
"""


def test_parse_smi_devices_and_processes():
    devices = parse_smi_devices(DEVICES)
    assert devices == [
        {
            "index": 0,
            "uuid": "GPU-aaa",
            "name": "NVIDIA GeForce RTX 5070 Laptop GPU",
            "total_mb": 8151,
            "used_mb": 2415,
            "free_mb": 5736,
        }
    ]
    processes = parse_smi_processes(PROCESSES)
    assert processes[0]["pid"] == 4242
    assert processes[0]["used_mb"] == 1800
    assert processes[1]["used_mb"] == 400


def test_gpu_split_loaded_idle_other_and_free(monkeypatch):
    monkeypatch.setattr(
        "openrecognition.gpu_memory.read_gpu_devices",
        lambda: parse_smi_devices(DEVICES),
    )
    monkeypatch.setattr(
        "openrecognition.gpu_memory.read_gpu_processes",
        lambda: parse_smi_processes(PROCESSES),
    )
    monkeypatch.setattr("openrecognition.gpu_memory._our_pids", lambda: {4242})
    monkeypatch.setattr("openrecognition.gpu_memory.time.time", lambda: 1_000.0)
    monkeypatch.setattr(
        "openrecognition.gpu_memory._gpu_sessions",
        lambda state: [
            {
                "name": "speaker_embedding",
                "label": "ResNet34",
                "memory_mb": 500,
                "last_used": 990.0,
                "on_gpu": True,
            },
            {
                "name": "face_embedding",
                "label": "MobileFace",
                "memory_mb": 250,
                "last_used": 100.0,
                "on_gpu": True,
            },
        ],
    )

    class State:
        def hardware_info(self):
            return {"accelerator": "cuda"}

    payload = gpu_memory_status(State())
    assert payload["available"] is True
    device = payload["devices"][0]
    assert device["loaded_mb"] + device["idle_mb"] == 1800
    assert device["loaded_mb"] == 1200
    assert device["idle_mb"] == 600
    assert device["other_mb"] == 615
    assert device["free_mb"] == 5736
    assert device["loaded_mb"] + device["idle_mb"] + device["other_mb"] + device["free_mb"] == 8151
    labels = {row["label"]: row for row in device["models"]}
    assert labels["ResNet34"]["idle"] is False
    assert labels["MobileFace"]["idle"] is True


def test_reserved_memory_counts_as_other(monkeypatch):
    monkeypatch.setattr(
        "openrecognition.gpu_memory.read_gpu_devices",
        lambda: [
            {
                "index": 0,
                "uuid": "GPU-aaa",
                "name": "GPU",
                "total_mb": 8151,
                "used_mb": 15,
                "free_mb": 7754,
            }
        ],
    )
    monkeypatch.setattr("openrecognition.gpu_memory.read_gpu_processes", lambda: [])
    monkeypatch.setattr("openrecognition.gpu_memory._gpu_sessions", lambda state: [])

    class State:
        def hardware_info(self):
            return {"accelerator": "cpu"}

    device = gpu_memory_status(State())["devices"][0]
    assert device["free_mb"] == 7754
    assert device["other_mb"] == 397
    assert device["loaded_mb"] == 0
    assert device["idle_mb"] == 0


def test_gpu_memory_hidden_when_no_device(monkeypatch):
    monkeypatch.setattr("openrecognition.gpu_memory.read_gpu_devices", lambda: [])

    class State:
        def hardware_info(self):
            return {"accelerator": "cpu"}

    payload = gpu_memory_status(State())
    assert payload["available"] is False
    assert payload["devices"] == []


def test_admin_gpu_endpoint(client, auth_headers):
    r = client.get("/v1/admin/models/gpu", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert "available" in body
    assert "devices" in body
    status = client.get("/v1/admin/models", headers=auth_headers)
    assert status.status_code == 200
    assert "gpu" in status.json()
