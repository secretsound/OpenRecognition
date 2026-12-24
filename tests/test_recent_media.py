"""Recent media cache eviction."""

from openrecognition.recent_media import RecentMediaCache


def test_recent_media_round_trip_and_eviction():
    cache = RecentMediaCache(max_items=2, max_bytes=100, ttl_seconds=60)
    cache.put("a", b"1234", modality="audio", filename="a.wav", content_type="audio/wav")
    cache.put("b", b"5678", modality="image", filename="b.jpg", content_type="image/jpeg")
    cache.put("c", b"90", modality="video", filename="c.mp4", content_type="video/mp4")
    assert cache.get("a") is None
    assert cache.get("b") is not None
    assert cache.get("c") is not None
    assert cache.has("c")
