"""Short-lived cache of recognition request media for profile creation."""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from dataclasses import dataclass


@dataclass
class RecentMedia:
    data: bytes
    content_type: str
    filename: str
    modality: str
    source_url: str | None = None


class RecentMediaCache:
    """Keep recent recognize payloads so an unknown event can become a sample."""

    def __init__(
        self,
        *,
        max_items: int = 16,
        max_bytes: int = 32 * 1024 * 1024,
        ttl_seconds: float = 3600.0,
    ) -> None:
        self.max_items = max_items
        self.max_bytes = max_bytes
        self.ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._items: OrderedDict[str, tuple[float, RecentMedia]] = OrderedDict()
        self._bytes = 0

    def put(
        self,
        request_id: str,
        data: bytes,
        *,
        modality: str,
        filename: str,
        content_type: str,
        source_url: str | None = None,
    ) -> None:
        if not request_id or not data:
            return
        if len(data) > self.max_bytes:
            return
        item = RecentMedia(
            data=data,
            content_type=content_type or "application/octet-stream",
            filename=filename or "clip",
            modality=modality,
            source_url=source_url,
        )
        now = time.monotonic()
        with self._lock:
            self._purge_locked(now)
            existing = self._items.pop(request_id, None)
            if existing:
                self._bytes -= len(existing[1].data)
            self._items[request_id] = (now, item)
            self._bytes += len(data)
            self._evict_locked()

    def get(self, request_id: str | None) -> RecentMedia | None:
        if not request_id:
            return None
        now = time.monotonic()
        with self._lock:
            self._purge_locked(now)
            row = self._items.get(request_id)
            if not row:
                return None
            self._items.move_to_end(request_id)
            return row[1]

    def has(self, request_id: str | None) -> bool:
        return self.get(request_id) is not None

    def _purge_locked(self, now: float) -> None:
        expired = [
            key
            for key, (created, _) in self._items.items()
            if now - created > self.ttl_seconds
        ]
        for key in expired:
            _, item = self._items.pop(key)
            self._bytes -= len(item.data)

    def _evict_locked(self) -> None:
        while self._items and (
            len(self._items) > self.max_items or self._bytes > self.max_bytes
        ):
            _, (_, item) = self._items.popitem(last=False)
            self._bytes -= len(item.data)
