"""Kept enrollment files can be downloaded for preview."""

from tests.helpers import wav_bytes


def test_sample_media_requires_keep_retention(client, auth_headers):
    created = client.post(
        "/v1/enrollments",
        headers=auth_headers,
        data={"type": "person", "label": "keptvoice"},
        files=[("files", ("take.wav", wav_bytes(), "audio/wav"))],
    )
    assert created.status_code == 200
    eid = created.json()["id"]
    samples = client.get(f"/v1/enrollments/{eid}/samples", headers=auth_headers).json()
    sample_id = samples[0]["id"]
    missing = client.get(
        f"/v1/enrollments/{eid}/samples/{sample_id}/media",
        headers=auth_headers,
    )
    assert missing.status_code == 404

    client.patch(
        "/v1/admin/settings",
        headers=auth_headers,
        json={"enrollment_media_retention": "keep"},
    )
    kept = client.post(
        f"/v1/enrollments/{eid}/samples",
        headers=auth_headers,
        files=[("files", ("kept.wav", wav_bytes(freq=520), "audio/wav"))],
    )
    assert kept.status_code == 200
    samples = client.get(f"/v1/enrollments/{eid}/samples", headers=auth_headers).json()
    stored = next(row for row in samples if row["media_stored"])
    media = client.get(
        f"/v1/enrollments/{eid}/samples/{stored['id']}/media",
        headers=auth_headers,
    )
    assert media.status_code == 200
    assert media.content
    client.patch(
        "/v1/admin/settings",
        headers=auth_headers,
        json={"enrollment_media_retention": "embeddings_only"},
    )
