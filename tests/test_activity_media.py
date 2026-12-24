"""Recent recognition media can be fetched from an activity event."""

from tests.helpers import wav_bytes


def test_recognize_audio_exposes_recent_media(client, auth_headers):
    from openrecognition.api.routes.events import subscribe, unsubscribe

    wav = wav_bytes()
    queue = subscribe()
    recognized = client.post(
        "/v1/recognize/audio?mode=identify&dry_run=true",
        headers=auth_headers,
        files={"file": ("clip.wav", wav, "audio/wav")},
    )
    assert recognized.status_code == 200
    request_id = recognized.json()["meta"]["request_id"]
    logs = client.get("/v1/admin/logs?limit=5", headers=auth_headers).json()["items"]
    match = next(row for row in logs if row.get("request_id") == request_id)
    assert match["media_available"] is True

    detail = client.get(f"/v1/admin/logs/{match['id']}", headers=auth_headers)
    assert detail.status_code == 200
    assert detail.json()["id"] == match["id"]

    media = client.get(f"/v1/admin/logs/{match['id']}/media", headers=auth_headers)
    assert media.status_code == 200
    assert media.content == wav
    try:
        published = None
        while not queue.empty():
            item = queue.get_nowait()
            if item.get("type") == "recognition.log" and item["log"].get("request_id") == request_id:
                published = item["log"]
        assert published is not None
        assert published["media_available"] is True
    finally:
        unsubscribe(queue)


def test_missing_activity_media_is_not_found(client, auth_headers):
    missing = client.get("/v1/admin/logs/does-not-exist/media", headers=auth_headers)
    assert missing.status_code == 404
