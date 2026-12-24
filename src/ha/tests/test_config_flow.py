"""Config-flow helpers tested without a full Home Assistant core install."""

import sys
from pathlib import Path

import httpx
import pytest
import respx

COMPONENT_ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "openrecognition"
sys.path.insert(0, str(COMPONENT_ROOT))

from api_client import OpenRecognitionClient

BASE = "http://openrecognition.local:8080"


@respx.mock
@pytest.mark.asyncio
async def test_config_validation_connectivity():
    """Simulate config flow connectivity check."""
    respx.get(f"{BASE}/v1/capabilities").mock(
        return_value=httpx.Response(
            200,
            json={"pack": "edge", "recognition_types": ["speaker", "face"]},
        )
    )
    client = OpenRecognitionClient(BASE, "test-key")
    caps = await client.get_capabilities()
    assert "speaker" in str(caps.get("recognition_types", [])).lower()
