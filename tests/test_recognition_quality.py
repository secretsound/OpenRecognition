"""Recognition decisions: unknown faces, close calls, multi-face, URL thresholds."""

import io

import numpy as np
from PIL import Image

from openrecognition.gallery.match import MATCH_MARGIN, is_close_call
from openrecognition.inference.inference_policy import InferencePolicy
from openrecognition.inference.session_pool import ModelSessionPool
from openrecognition.inference.video_demux import covering_fps
from openrecognition.inference.vision import VISUAL_DIM, VisionEngine
from openrecognition.models.schemas import EntityResult
from openrecognition.pipelines.video import fuse_person_entities
from tests.helpers import wav_bytes


def _png(color=(100, 150, 200), size=(128, 128)) -> bytes:
    img = Image.new("RGB", size, color=color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _engine(tmp_path) -> VisionEngine:
    pool = ModelSessionPool(tmp_path / "pack")
    policy = InferencePolicy(pool, "heuristic")
    return VisionEngine(pool, policy)


def _axis(index: int = 0) -> np.ndarray:
    vec = np.zeros(VISUAL_DIM, dtype=np.float32)
    vec[index] = 1.0
    return vec


def test_close_call_needs_a_gap():
    assert not is_close_call(0.92, None)
    assert not is_close_call(0.92, 0.80)
    assert is_close_call(0.92, 0.92 - MATCH_MARGIN + 0.01)


def test_covering_fps_spreads_long_clips():
    assert covering_fps(2.0, 24) == 3.0
    assert covering_fps(60.0, 24) == 24 / 60
    assert covering_fps(120.0, 24) < 1.0


def test_vision_unknown_uses_best_similarity(tmp_path):
    vision = _engine(tmp_path)
    enrolled = _axis(0)
    query = _axis(0) * 0.6
    query[1] = np.float32(np.sqrt(1.0 - 0.36))
    gallery = [
        {
            "id": "p1",
            "label": "Ada",
            "type": "person",
            "threshold": None,
            "vector": enrolled,
        }
    ]
    hits = vision.match_gallery(query, gallery, {"person"}, 0.75, True, "face")
    assert hits[0]["label"] == "unknown"
    assert hits[0]["confidence"] >= 0.75 * 0.5
    assert vision.match_gallery(query, gallery, {"person"}, 0.75, False, "face") == []


def test_vision_close_call_is_unknown(tmp_path):
    vision = _engine(tmp_path)
    query = _axis(0)
    gallery = [
        {
            "id": "a",
            "label": "Ada",
            "type": "person",
            "threshold": None,
            "vector": _axis(0),
        },
        {
            "id": "b",
            "label": "Bea",
            "type": "person",
            "threshold": None,
            "vector": _axis(0) * 0.98 + _axis(1) * 0.2,
        },
    ]
    gallery[1]["vector"] = gallery[1]["vector"] / np.linalg.norm(gallery[1]["vector"])
    hits = vision.match_gallery(query, gallery, {"person"}, 0.5, True, "face")
    assert hits[0]["label"] == "unknown"


def test_recognize_image_scores_every_face(tmp_path):
    vision = _engine(tmp_path)
    ada = _axis(0)
    bea = _axis(1)
    gallery = [
        {
            "id": "ada",
            "label": "Ada",
            "type": "person",
            "threshold": None,
            "model_version": vision.current_face_model_version(),
            "vector": ada,
        },
        {
            "id": "bea",
            "label": "Bea",
            "type": "person",
            "threshold": None,
            "model_version": vision.current_face_model_version(),
            "vector": bea,
        },
    ]
    vision.face_detector_loaded = lambda: True  # type: ignore[method-assign]
    vision._detect_face_boxes = lambda _pixels: [  # type: ignore[method-assign]
        [0.0, 0.0, 40.0, 40.0],
        [60.0, 0.0, 100.0, 40.0],
    ]

    def fake_embed(_image, bbox=None):
        if bbox and bbox[0] < 50:
            return ada
        return bea

    vision.embed_face_target = fake_embed  # type: ignore[method-assign]
    entities, _diag = vision.recognize_image(
        _png(),
        gallery,
        include_pets=False,
        include_objects=False,
        min_confidence=0.75,
        return_unknown=False,
    )
    assert sorted(item["label"] for item in entities) == ["Ada", "Bea"]
    assert all(item.get("bbox") for item in entities)


def test_recognize_image_skips_full_frame_when_no_face(tmp_path):
    vision = _engine(tmp_path)
    image = _png()
    vector = vision.embed_face(image)
    gallery = [
        {
            "id": "ada",
            "label": "Ada",
            "type": "person",
            "threshold": None,
            "model_version": vision.current_face_model_version(),
            "vector": vector,
        }
    ]
    vision.face_detector_loaded = lambda: True  # type: ignore[method-assign]
    vision._detect_face_boxes = lambda _pixels: []  # type: ignore[method-assign]
    entities, diag = vision.recognize_image(
        image,
        gallery,
        include_pets=False,
        include_objects=False,
        min_confidence=0.5,
        return_unknown=True,
    )
    assert entities == []
    assert diag is not None
    assert any("No face" in note for note in diag["notes"])


def test_fuse_person_entities_collapses_agreeing_hits():
    fused = fuse_person_entities(
        [
            EntityResult(
                entity_id="p1",
                label="Ada",
                type="person",
                recognition_type="speaker",
                confidence=0.88,
                modality="audio",
            ),
            EntityResult(
                entity_id="p1",
                label="Ada",
                type="person",
                recognition_type="face",
                confidence=0.91,
                modality="image",
                bbox=[1.0, 2.0, 3.0, 4.0],
            ),
            EntityResult(
                entity_id="pet1",
                label="Pepper",
                type="pet",
                recognition_type="pet_identity",
                confidence=0.8,
                modality="image",
            ),
        ]
    )
    labels = [item.label for item in fused]
    assert labels.count("Ada") == 1
    person = next(item for item in fused if item.label == "Ada")
    assert person.recognition_type == "person"
    assert person.modality == "video"
    assert person.confidence == 0.91
    assert person.attributes["fused"] is True
    assert "Pepper" in labels


def test_image_url_honors_match_policy(client, auth_headers, monkeypatch):
    seen: dict = {}
    real = client.app.state.app_state.vision.recognize_image

    def wrapped(*args, **kwargs):
        seen["min_confidence"] = kwargs.get("min_confidence")
        return real(*args, **kwargs)

    async def fake_fetch(url, max_bytes):
        return _png()

    monkeypatch.setattr(client.app.state.app_state.vision, "recognize_image", wrapped)
    monkeypatch.setattr("openrecognition.api.routes.recognize.fetch_bounded", fake_fetch)
    response = client.post(
        "/v1/recognize/image/url",
        headers=auth_headers,
        json={
            "url": "http://example.com/snap.jpg",
            "match_policy": {"min_confidence": 0.91, "return_unknown": False},
        },
    )
    assert response.status_code == 200
    assert seen["min_confidence"] == 0.91


def test_yolo_backpack_is_an_object_not_a_pet():
    from openrecognition.inference.yolo_detect import OBJECT_CLASS_IDS, PET_CLASS_IDS

    assert 16 in PET_CLASS_IDS  # dog
    assert 24 not in PET_CLASS_IDS  # backpack
    assert 24 in OBJECT_CLASS_IDS
    assert 26 in OBJECT_CLASS_IDS  # handbag
    assert 28 in OBJECT_CLASS_IDS  # suitcase
    assert PET_CLASS_IDS.isdisjoint(OBJECT_CLASS_IDS)


def test_enrolled_sound_matches_when_gate_rejects(client, auth_headers, monkeypatch):
    from openrecognition.models.schemas import GateResponse

    clip = wav_bytes(duration=0.8, freq=173)
    created = client.post(
        "/v1/enrollments",
        headers=auth_headers,
        data={"type": "sound", "label": "FrontBell"},
        files=[("files", ("bell.wav", clip, "audio/wav"))],
    )
    assert created.status_code == 200, created.text
    enrollment_id = created.json()["id"]

    def reject(_data):
        return GateResponse(
            gate="reject",
            reason="music",
            scores={"speech": 0.1, "music": 0.8, "noise": 0.1},
            latency_ms=1.0,
        )

    monkeypatch.setattr(client.app.state.app_state.gate, "run", reject)
    try:
        response = client.post(
            "/v1/recognize/audio?include_candidates=true",
            headers=auth_headers,
            files={"file": ("bell.wav", clip, "audio/wav")},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["gate"] == "reject"
        labels = [item["label"] for item in body["entities"] if item.get("entity_id")]
        assert "FrontBell" in labels
        hit = next(item for item in body["entities"] if item["label"] == "FrontBell")
        assert hit["type"] == "sound"
        assert hit["recognition_type"] == "sound"
    finally:
        client.delete(f"/v1/enrollments/{enrollment_id}", headers=auth_headers)


def test_sound_events_run_when_gate_rejects(client, auth_headers):
    state = client.app.state.app_state
    previous = state.default_include_sound_events
    state.default_include_sound_events = True
    try:
        response = client.post(
            "/v1/recognize/audio",
            headers=auth_headers,
            files={"file": ("tone.wav", wav_bytes(duration=0.6, freq=440), "audio/wav")},
        )
    finally:
        state.default_include_sound_events = previous
    assert response.status_code == 200
    body = response.json()
    sound_labels = [
        item["label"]
        for item in body["entities"]
        if item["recognition_type"] == "sound_event"
    ]
    assert sound_labels, "sound events should run even when the speech gate rejects"


def test_video_job_dispatches_no_match(client, auth_headers, monkeypatch):
    seen: list[str] = []

    def fake_validate(data, *, max_duration_sec, max_bytes):
        return 1.5

    def fake_recognize(app_state, data, **kwargs):
        return ([], None, None, None, ["No matches found in the selected video segment."])

    async def fake_dispatch(event, payload, dry_run=False, **kwargs):
        seen.append(event)

    monkeypatch.setattr("openrecognition.api.routes.jobs.validate_video_clip", fake_validate)
    monkeypatch.setattr("openrecognition.api.routes.jobs.recognize_video_bytes", fake_recognize)
    monkeypatch.setattr(
        client.app.state.app_state.webhooks,
        "dispatch_recognition",
        fake_dispatch,
    )
    response = client.post(
        "/v1/jobs",
        headers=auth_headers,
        files={"file": ("clip.mp4", b"not-a-real-mp4", "video/mp4")},
    )
    assert response.status_code == 202
    assert "recognition.no_match" in seen
