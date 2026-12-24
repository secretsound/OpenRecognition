"""Unit tests for OpenRecognition HA API client (no Home Assistant runtime)."""

import sys
from pathlib import Path

import httpx
import pytest
import respx

# Import api_client module without Home Assistant package layout
COMPONENT_ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "openrecognition"
sys.path.insert(0, str(COMPONENT_ROOT))

from api_client import (
    OpenRecognitionAuthError,
    OpenRecognitionClient,
    OpenRecognitionSslError,
)

BASE = "http://127.0.0.1:8080"


@respx.mock
@pytest.mark.asyncio
async def test_get_capabilities():
    respx.get(f"{BASE}/v1/capabilities").mock(
        return_value=httpx.Response(200, json={"pack": "edge", "recognition_types": ["speaker"]})
    )
    client = OpenRecognitionClient(BASE, "secret")
    caps = await client.get_capabilities()
    assert caps["pack"] == "edge"


@respx.mock
@pytest.mark.asyncio
async def test_recognize_audio_identify():
    respx.post(f"{BASE}/v1/recognize/audio").mock(
        return_value=httpx.Response(
            200,
            json={
                "entities": [
                    {
                        "entity_id": "uuid-1",
                        "label": "voicetest",
                        "type": "person",
                        "recognition_type": "speaker",
                        "confidence": 0.91,
                        "modality": "audio",
                    }
                ],
                "gate": "accept",
                "meta": {"pack": "edge", "latency_ms": 12.0, "request_id": "r1"},
            },
        )
    )
    client = OpenRecognitionClient(BASE, "secret")
    result = await client.recognize_audio(b"RIFF", mode="identify", min_confidence=0.5)
    assert result["entities"][0]["label"] == "voicetest"


@respx.mock
@pytest.mark.asyncio
async def test_audio_gate():
    respx.post(f"{BASE}/v1/audio/gate").mock(
        return_value=httpx.Response(200, json={"gate": "accept", "scores": {"speech": 0.9}})
    )
    client = OpenRecognitionClient(BASE, "secret")
    gate = await client.audio_gate(b"RIFF")
    assert gate["gate"] == "accept"


@respx.mock
@pytest.mark.asyncio
async def test_create_webhook():
    respx.post(f"{BASE}/v1/integrations/webhooks").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "wh-1",
                "url": "http://ha.local/api/webhook/x",
                "events": ["recognition.match"],
                "filters": {},
                "debounce_seconds": 30,
                "created_at": "2026-01-01T00:00:00Z",
            },
        )
    )
    client = OpenRecognitionClient(BASE, "secret")
    sub = await client.create_webhook("http://ha.local/api/webhook/x")
    assert sub["id"] == "wh-1"
    sent = respx.calls.last.request
    assert b'"filters":{}' in sent.content.replace(b" ", b"")
    assert b"recognition.no_match" in sent.content


@respx.mock
@pytest.mark.asyncio
async def test_invalid_auth():
    respx.get(f"{BASE}/v1/capabilities").mock(return_value=httpx.Response(401, text="nope"))
    client = OpenRecognitionClient(BASE, "bad")
    with pytest.raises(OpenRecognitionAuthError):
        await client.get_capabilities()


@respx.mock
@pytest.mark.asyncio
async def test_recognize_image_url_sends_min_confidence():
    route = respx.post(f"{BASE}/v1/recognize/image/url").mock(
        return_value=httpx.Response(
            200,
            json={"entities": [], "meta": {"latency_ms": 1.0}},
        )
    )
    client = OpenRecognitionClient(BASE, "secret")
    await client.recognize_image_url(
        "http://frigate.local/snap.jpg",
        min_confidence=0.82,
        camera_id="front_door",
    )
    request = route.calls.last.request
    assert request.url.params["min_confidence"] == "0.82"
    assert b'"min_confidence":0.82' in request.content.replace(b" ", b"")


@respx.mock
@pytest.mark.asyncio
async def test_recognize_video_posts_clip():
    route = respx.post(f"{BASE}/v1/recognize/video").mock(
        return_value=httpx.Response(
            200,
            json={"entities": [], "meta": {"latency_ms": 1.0}},
        )
    )
    client = OpenRecognitionClient(BASE, "secret")
    await client.recognize_video(
        b"fake-mp4",
        min_confidence=0.8,
        camera_id="front_door",
        filename="clip.mp4",
    )
    request = route.calls.last.request
    assert request.url.params["min_confidence"] == "0.8"
    assert request.url.params["camera_id"] == "front_door"


def test_ssl_error_helper():
    from api_client import _is_ssl_error

    assert _is_ssl_error(httpx.ConnectError("SSL: CERTIFICATE_VERIFY_FAILED"))
    assert not _is_ssl_error(httpx.ConnectError("Connection refused"))
    assert issubclass(OpenRecognitionSslError, Exception)

