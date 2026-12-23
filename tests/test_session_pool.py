import time
from pathlib import Path

import pytest

from openrecognition.inference.session_pool import ModelSessionPool

PACK = Path(__file__).resolve().parents[1] / "model-packs" / "edge"
SILERO = PACK / "silero_vad.onnx"
SPEAKER = PACK / "speaker_embedding.onnx"


def test_list_models_without_onnx():
    pool = ModelSessionPool(PACK)
    models = pool.list_models()
    if not SILERO.exists():
        assert "heuristic" in models
    else:
        assert "silero_vad" in models


def test_warmup_loads_only_active_slots():
    if not SILERO.exists() or not SPEAKER.exists():
        pytest.skip("edge ONNX files are not downloaded")
    pool = ModelSessionPool(PACK)
    pool.set_active_models(
        {
            "silero_vad": {
                "key": "silero_vad",
                "version": "silero-vad-v4",
                "filename": "silero_vad.onnx",
                "settings": {},
            }
        }
    )
    loaded = pool.warmup_active()
    assert loaded == ["silero_vad"]
    assert pool.loaded_session_names() == ["silero_vad"]
    assert "speaker_embedding" not in pool.loaded_session_names()


def test_unload_idle_drops_unused_sessions():
    if not SILERO.exists():
        pytest.skip("silero_vad.onnx is not downloaded")
    pool = ModelSessionPool(PACK, idle_unload_minutes=1)
    pool.set_active_models(
        {
            "silero_vad": {
                "key": "silero_vad",
                "version": "silero-vad-v4",
                "filename": "silero_vad.onnx",
                "settings": {},
            }
        }
    )
    assert pool.get_session("silero_vad") is not None
    pool._last_used["silero_vad"] = time.time() - 120
    unloaded = pool.unload_idle()
    assert unloaded == ["silero_vad"]
    assert pool.loaded_session_names() == []


def test_unload_idle_disabled_when_zero():
    if not SILERO.exists():
        pytest.skip("silero_vad.onnx is not downloaded")
    pool = ModelSessionPool(PACK, idle_unload_minutes=0)
    pool.set_active_models(
        {
            "silero_vad": {
                "key": "silero_vad",
                "version": "silero-vad-v4",
                "filename": "silero_vad.onnx",
                "settings": {},
            }
        }
    )
    pool.get_session("silero_vad")
    pool._last_used["silero_vad"] = time.time() - 10_000
    assert pool.unload_idle() == []
    assert pool.loaded_session_names() == ["silero_vad"]


def test_drop_all_sessions_clears_pool():
    if not SILERO.exists():
        pytest.skip("silero_vad.onnx is not downloaded")
    pool = ModelSessionPool(PACK)
    pool.set_active_models(
        {
            "silero_vad": {
                "key": "silero_vad",
                "version": "silero-vad-v4",
                "filename": "silero_vad.onnx",
                "settings": {},
            }
        }
    )
    pool.warmup_active()
    pool.drop_all_sessions()
    assert pool.loaded_session_names() == []
