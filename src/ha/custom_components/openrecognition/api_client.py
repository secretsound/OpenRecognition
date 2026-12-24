"""Async HTTP client for the OpenRecognition REST API (no FastAPI coupling)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import httpx

_LOGGER = logging.getLogger(__name__)


class OpenRecognitionError(Exception):
    """Base error for API failures."""


class OpenRecognitionAuthError(OpenRecognitionError):
    """401/403 from the service."""


class OpenRecognitionConnectionError(OpenRecognitionError):
    """Network or timeout failure."""


class OpenRecognitionSslError(OpenRecognitionConnectionError):
    """TLS certificate could not be verified."""


def _is_ssl_error(exc: BaseException) -> bool:
    text = str(exc).lower()
    return any(
        token in text
        for token in ("ssl", "certificate", "cert verify", "tlsv1", "handshake")
    )


class OpenRecognitionClient:
    """Thin async client for OpenRecognition v1 endpoints."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        verify_ssl: bool = True,
        timeout: float = 30.0,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._headers = {
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
        }
        self._verify = verify_ssl
        self._timeout = timeout

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self._base,
            headers=self._headers,
            verify=self._verify,
            timeout=self._timeout,
        )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        try:
            async with self._client() as client:
                resp = await client.request(
                    method,
                    path,
                    json=json,
                    files=files,
                    params=params,
                )
        except httpx.TimeoutException as exc:
            raise OpenRecognitionConnectionError("Request timed out") from exc
        except httpx.HTTPError as exc:
            if _is_ssl_error(exc):
                raise OpenRecognitionSslError(
                    "Could not verify the SSL certificate. "
                    "Turn off Verify SSL for a self-signed LAN certificate."
                ) from exc
            raise OpenRecognitionConnectionError(str(exc)) from exc

        if resp.status_code in (401, 403):
            raise OpenRecognitionAuthError(resp.text or f"HTTP {resp.status_code}")
        if resp.status_code >= 400:
            raise OpenRecognitionError(resp.text or f"HTTP {resp.status_code}")
        if resp.status_code == 204:
            return None
        if not resp.content:
            return None
        return resp.json()

    async def get_capabilities(self) -> dict[str, Any]:
        return await self._request("GET", "/v1/capabilities")

    async def list_enrollments(self, etype: str | None = None) -> list[dict[str, Any]]:
        params = {"type": etype} if etype else None
        result = await self._request("GET", "/v1/enrollments", params=params)
        return result if isinstance(result, list) else []

    async def get_presence(self) -> list[dict[str, Any]]:
        result = await self._request("GET", "/v1/presence")
        return result if isinstance(result, list) else []

    async def audio_gate(self, audio: bytes, filename: str = "audio.wav") -> dict[str, Any]:
        files = {"file": (filename, audio, "audio/wav")}
        return await self._request("POST", "/v1/audio/gate", files=files)

    async def recognize_audio(
        self,
        audio: bytes,
        *,
        mode: str = "identify",
        min_confidence: float | None = None,
        return_unknown: bool | None = None,
        camera_id: str | None = None,
        zone: str | None = None,
        dry_run: bool = False,
        include_candidates: bool = False,
        filename: str = "audio.wav",
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"mode": mode, "dry_run": dry_run}
        if min_confidence is not None:
            params["min_confidence"] = min_confidence
        if return_unknown is not None:
            params["return_unknown"] = return_unknown
        if camera_id:
            params["camera_id"] = camera_id
        if zone:
            params["zone"] = zone
        if include_candidates:
            params["include_candidates"] = True
        files = {"file": (filename, audio, "audio/wav")}
        return await self._request("POST", "/v1/recognize/audio", files=files, params=params)

    async def recognize_image(
        self,
        image: bytes,
        *,
        min_confidence: float | None = None,
        return_unknown: bool | None = None,
        camera_id: str | None = None,
        zone: str | None = None,
        dry_run: bool = False,
        include_candidates: bool = False,
        content_type: str = "image/jpeg",
        filename: str = "image.jpg",
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"dry_run": dry_run}
        if min_confidence is not None:
            params["min_confidence"] = min_confidence
        if return_unknown is not None:
            params["return_unknown"] = return_unknown
        if camera_id:
            params["camera_id"] = camera_id
        if zone:
            params["zone"] = zone
        if include_candidates:
            params["include_candidates"] = True
        files = {"file": (filename, image, content_type)}
        return await self._request("POST", "/v1/recognize/image", files=files, params=params)

    async def recognize_image_url(
        self,
        url: str,
        *,
        min_confidence: float | None = None,
        camera_id: str | None = None,
        zone: str | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"url": url}
        params: dict[str, Any] = {}
        if min_confidence is not None:
            params["min_confidence"] = min_confidence
            body["match_policy"] = {"min_confidence": min_confidence}
        if camera_id or zone:
            body["context"] = {}
            if camera_id:
                body["context"]["camera_id"] = camera_id
            if zone:
                body["context"]["zone"] = zone
        if dry_run:
            params["dry_run"] = True
        return await self._request(
            "POST",
            "/v1/recognize/image/url",
            json=body,
            params=params or None,
        )

    async def recognize_video(
        self,
        video: bytes,
        *,
        min_confidence: float | None = None,
        return_unknown: bool | None = None,
        camera_id: str | None = None,
        zone: str | None = None,
        dry_run: bool = False,
        include_candidates: bool = False,
        video_modalities: str | None = None,
        filename: str = "clip.mp4",
        content_type: str = "video/mp4",
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"dry_run": dry_run}
        if min_confidence is not None:
            params["min_confidence"] = min_confidence
        if return_unknown is not None:
            params["return_unknown"] = return_unknown
        if camera_id:
            params["camera_id"] = camera_id
        if zone:
            params["zone"] = zone
        if include_candidates:
            params["include_candidates"] = True
        if video_modalities:
            params["video_modalities"] = video_modalities
        files = {"file": (filename, video, content_type)}
        timeout = max(self._timeout, 120.0)
        try:
            async with httpx.AsyncClient(
                base_url=self._base,
                headers=self._headers,
                verify=self._verify,
                timeout=timeout,
            ) as client:
                resp = await client.post(
                    "/v1/recognize/video",
                    files=files,
                    params=params,
                )
        except httpx.TimeoutException as exc:
            raise OpenRecognitionConnectionError("Request timed out") from exc
        except httpx.HTTPError as exc:
            if _is_ssl_error(exc):
                raise OpenRecognitionSslError(
                    "Could not verify the SSL certificate. "
                    "Turn off Verify SSL for a self-signed LAN certificate."
                ) from exc
            raise OpenRecognitionConnectionError(str(exc)) from exc
        if resp.status_code in (401, 403):
            raise OpenRecognitionAuthError(resp.text or f"HTTP {resp.status_code}")
        if resp.status_code >= 400:
            raise OpenRecognitionError(resp.text or f"HTTP {resp.status_code}")
        return resp.json()

    async def create_webhook(
        self,
        url: str,
        *,
        events: list[str] | None = None,
        filters: dict[str, Any] | None = None,
        debounce_seconds: int = 30,
    ) -> dict[str, Any]:
        payload = {
            "url": url,
            "events": events
            or ["recognition.match", "recognition.unknown", "recognition.no_match"],
            "filters": filters if filters is not None else {},
            "debounce_seconds": debounce_seconds,
        }
        return await self._request("POST", "/v1/integrations/webhooks", json=payload)

    async def delete_webhook(self, subscription_id: str) -> None:
        await self._request("DELETE", f"/v1/integrations/webhooks/{subscription_id}")

    @staticmethod
    def read_file(path: str) -> tuple[bytes, str, str]:
        """Read local file; return (bytes, filename, content_type guess)."""
        p = Path(path)
        data = p.read_bytes()
        suffix = p.suffix.lower()
        if suffix in (".wav",):
            return data, p.name, "audio/wav"
        if suffix in (".mp3",):
            return data, p.name, "audio/mpeg"
        if suffix in (".png",):
            return data, p.name, "image/png"
        if suffix in (".webp",):
            return data, p.name, "image/webp"
        if suffix in (".mp4", ".m4v"):
            return data, p.name, "video/mp4"
        if suffix in (".webm",):
            return data, p.name, "video/webm"
        if suffix in (".mov",):
            return data, p.name, "video/quicktime"
        return data, p.name, "image/jpeg"
