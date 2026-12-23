"""ONNX Runtime execution provider selection."""

from openrecognition.inference.providers import (
    accelerator_name,
    select_execution_providers,
)


def test_auto_prefers_cuda_then_openvino_then_cpu():
    assert select_execution_providers(
        ["CPUExecutionProvider", "CUDAExecutionProvider", "OpenVINOExecutionProvider"]
    ) == [
        "CUDAExecutionProvider",
        "OpenVINOExecutionProvider",
        "CPUExecutionProvider",
    ]


def test_auto_falls_back_to_cpu():
    assert select_execution_providers(["AzureExecutionProvider", "CPUExecutionProvider"]) == [
        "CPUExecutionProvider"
    ]


def test_requested_cuda_keeps_cpu_fallback(monkeypatch):
    monkeypatch.setenv("OPENRECOGNITION_ORT_PROVIDERS", "cuda")
    assert select_execution_providers(["CUDAExecutionProvider", "CPUExecutionProvider"]) == [
        "CUDAExecutionProvider",
        "CPUExecutionProvider",
    ]


def test_missing_requested_provider_uses_cpu(monkeypatch):
    monkeypatch.setenv("OPENRECOGNITION_ORT_PROVIDERS", "cuda")
    assert select_execution_providers(["CPUExecutionProvider"]) == ["CPUExecutionProvider"]


def test_accelerator_name():
    assert accelerator_name(["CUDAExecutionProvider", "CPUExecutionProvider"]) == "cuda"
    assert accelerator_name(["OpenVINOExecutionProvider", "CPUExecutionProvider"]) == "openvino"
    assert accelerator_name(["CPUExecutionProvider"]) == "cpu"
