"""Model download progress is visible while a download runs."""


def test_download_progress_idle(client, auth_headers):
    idle = client.get("/v1/admin/models/download/progress", headers=auth_headers)
    assert idle.status_code == 200
    assert idle.json()["active"] is False


def test_download_progress_updates_during_download(client, auth_headers, monkeypatch):
    seen = {}

    def fake_download(pack_dir, keys=None, force=False, extra_specs=None, on_progress=None):
        if on_progress:
            on_progress("silero_vad", 50, 100)
        state = client.app.state.app_state
        seen.update(state.download_progress)
        return [{"key": "silero_vad", "status": "skipped", "message": "already present (mocked)"}]

    monkeypatch.setattr(
        "openrecognition.api.routes.models_admin.download_models",
        fake_download,
    )
    response = client.post(
        "/v1/admin/models/download",
        headers=auth_headers,
        json={"keys": ["silero_vad"]},
    )
    assert response.status_code == 200
    assert seen["bytes_done"] == 50
    assert seen["bytes_total"] == 100
    idle = client.get("/v1/admin/models/download/progress", headers=auth_headers)
    assert idle.json()["active"] is False
