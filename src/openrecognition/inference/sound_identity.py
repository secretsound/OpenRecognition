"""Named sound matching from enrolled clips.

Speaker embeddings are trained for voices. Enrolled doorbells, barks, and
similar clips use YAMNet's 1024-d embedding when the classifier is loaded,
and a spectral heuristic otherwise. Older sound samples stored with a
speaker model version still match through the speaker embedder.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from openrecognition.gallery import match
from openrecognition.gallery.match import (
    accept_threshold,
    is_close_call,
    rank_gallery_matches,
    runner_up_similarity,
)
from openrecognition.inference.audio_gate import load_wav_pcm, resample
from openrecognition.inference.onnx_helpers import run_session
from openrecognition.inference.session_pool import ModelSessionPool

HEURISTIC_DIM = 192
YAMNET_EMBED_DIM = 1024
HEURISTIC_MODEL_VERSION = "sound-heuristic-v1"
YAMNET_MODEL_VERSION = "yamnet-embed-v1"

_SOUND_PROJ: np.ndarray | None = None


def _sound_projection(in_dim: int) -> np.ndarray:
    global _SOUND_PROJ
    if _SOUND_PROJ is None or _SOUND_PROJ.shape[1] != in_dim:
        rng = np.random.default_rng(7)
        proj = rng.standard_normal((HEURISTIC_DIM, in_dim), dtype=np.float32)
        proj /= np.linalg.norm(proj, axis=0, keepdims=True) + 1e-9
        _SOUND_PROJ = proj
    return _SOUND_PROJ


def heuristic_sound_embedding(audio: np.ndarray, sr: int) -> np.ndarray:
    audio = resample(audio, sr, 16000)
    if len(audio) < 1600:
        audio = np.pad(audio, (0, 1600 - len(audio)))
    frame_len = 400
    hops: list[np.ndarray] = []
    for i in range(0, len(audio) - frame_len, frame_len // 2):
        frame = audio[i : i + frame_len]
        spec = np.abs(np.fft.rfft(frame * np.hanning(len(frame))))
        hops.append(spec[:80])
    if not hops:
        hops = [np.zeros(80, dtype=np.float32)]
    stack = np.stack(hops)
    feat = np.concatenate(
        [
            np.mean(stack, axis=0),
            np.std(stack, axis=0),
            np.max(stack, axis=0),
            [np.mean(audio), np.std(audio), float(np.max(np.abs(audio)))],
        ],
        dtype=np.float32,
    )
    emb = _sound_projection(feat.size) @ feat
    norm = np.linalg.norm(emb)
    if norm > 1e-9:
        emb = emb / norm
    return emb.astype(np.float32)


def yamnet_embedding(session: Any, audio: np.ndarray, sr: int) -> np.ndarray:
    """Mean YAMNet embedding across frames, L2-normalized."""
    audio = resample(audio, sr, 16000)
    if len(audio) < 1600:
        audio = np.pad(audio, (0, 1600 - len(audio)))
    waveform = audio.astype(np.float32)
    inp_name = session.get_inputs()[0].name
    outputs = run_session(session, {inp_name: waveform})
    if len(outputs) < 2:
        raise RuntimeError("YAMNet session did not return embeddings")
    emb = np.asarray(outputs[1], dtype=np.float32)
    if emb.ndim == 1:
        vec = emb
    else:
        vec = emb.mean(axis=0)
    if vec.size != YAMNET_EMBED_DIM:
        raise RuntimeError(f"Unexpected YAMNet embedding size {vec.size}")
    norm = float(np.linalg.norm(vec))
    if norm > 1e-9:
        vec = vec / norm
    return vec.astype(np.float32)


class SoundEngine:
    def __init__(
        self,
        pool: ModelSessionPool,
        policy: Any | None = None,
        speaker: Any | None = None,
    ):
        from openrecognition.inference.inference_policy import InferencePolicy

        self.pool = pool
        self.policy = policy or InferencePolicy(pool)
        self.speaker = speaker
        self.model_version = self.current_model_version()

    def current_model_version(self) -> str:
        if self.policy.get_session("audio_gate_classifier") is not None:
            return YAMNET_MODEL_VERSION
        return HEURISTIC_MODEL_VERSION

    def embed(self, audio_bytes: bytes) -> np.ndarray:
        audio, sr = load_wav_pcm(audio_bytes)
        self.model_version = self.current_model_version()
        session = self.policy.get_session("audio_gate_classifier")
        if session is not None:
            try:
                return yamnet_embedding(session, audio, sr)
            except Exception:
                pass
        return heuristic_sound_embedding(audio, sr)

    def _embed_for_version(self, audio_bytes: bytes, version: str) -> np.ndarray | None:
        active = self.current_model_version()
        if version == active or version in (HEURISTIC_MODEL_VERSION, YAMNET_MODEL_VERSION):
            if version == active:
                return self.embed(audio_bytes)
            if version == HEURISTIC_MODEL_VERSION:
                audio, sr = load_wav_pcm(audio_bytes)
                return heuristic_sound_embedding(audio, sr)
            session = self.policy.get_session("audio_gate_classifier")
            if session is None:
                return None
            audio, sr = load_wav_pcm(audio_bytes)
            return yamnet_embedding(session, audio, sr)
        if self.speaker is None:
            return None
        speaker_active = self.speaker.current_model_version()
        if version == speaker_active:
            return self.speaker.embed(audio_bytes)
        return None

    def _pick_best(
        self,
        vector: np.ndarray,
        rows: list[dict],
        min_confidence: float,
        threshold_fn=None,
    ):
        best = None
        best_accepted_sim = -1.0
        best_any_sim = -1.0
        best_thresh = min_confidence
        scored = 0
        accepted_scores: list[tuple[str, float]] = []
        thresh_of = threshold_fn or accept_threshold
        for item in rows:
            if item.get("type") != "sound":
                continue
            if item["vector"].size != vector.size:
                continue
            scored += 1
            sim = match.cosine_similarity(vector, item["vector"])
            if sim > best_any_sim:
                best_any_sim = sim
            thresh = thresh_of(item, min_confidence)
            if sim >= thresh:
                accepted_scores.append((str(item["id"]), sim))
            if sim >= thresh and sim > best_accepted_sim:
                best_accepted_sim = sim
                best = item
                best_thresh = thresh
        hit = None
        if best and not is_close_call(
            best_accepted_sim,
            runner_up_similarity(accepted_scores, str(best["id"])),
        ):
            hit = {
                "entity_id": best["id"],
                "label": best["label"],
                "type": "sound",
                "recognition_type": "sound",
                "confidence": best_accepted_sim,
                "modality": "audio",
                "threshold_used": best_thresh,
            }
        return hit, best_any_sim, scored

    def match_retained(
        self,
        audio_bytes: bytes,
        gallery: list[dict],
        min_confidence: float,
        return_unknown: bool,
        *,
        threshold_fn=None,
        top_k: int = 8,
    ) -> dict:
        active = self.current_model_version()
        groups: dict[str, list[dict]] = {}
        for item in gallery:
            if item.get("type") != "sound":
                continue
            version = str(item.get("model_version") or active)
            groups.setdefault(version, []).append(item)

        best_hit = None
        best_version = active
        best_vector = None
        best_any_sim = -1.0
        comparable = 0
        ranked: list[dict] = []
        for version, rows in groups.items():
            vector = self._embed_for_version(audio_bytes, version)
            if vector is None:
                continue
            hit, any_sim, scored = self._pick_best(
                vector, rows, min_confidence, threshold_fn
            )
            comparable += scored
            if any_sim > best_any_sim:
                best_any_sim = any_sim
            ranked.extend(
                rank_gallery_matches(
                    vector,
                    rows,
                    {"sound"},
                    min_confidence,
                    "sound",
                    "audio",
                    top_k=top_k,
                    threshold_fn=threshold_fn,
                )
            )
            if hit and (best_hit is None or hit["confidence"] > best_hit["confidence"]):
                best_hit = hit
                best_version = version
                best_vector = vector

        if best_hit:
            accepted = [
                (str(item.get("entity_id")), float(item.get("confidence") or 0.0))
                for item in ranked
                if item.get("accepted") and item.get("entity_id")
            ]
            if is_close_call(
                float(best_hit["confidence"]),
                runner_up_similarity(accepted, str(best_hit["entity_id"])),
            ):
                best_hit = None
                best_vector = None

        ranked.sort(key=lambda item: -item["confidence"])
        seen: set[str] = set()
        deduped: list[dict] = []
        for item in ranked:
            key = f"{item.get('entity_id')}:{item.get('recognition_type')}"
            if key in seen:
                continue
            seen.add(key)
            deduped.append(item)
            if len(deduped) >= top_k:
                break

        matches: list[dict] = []
        if best_hit:
            matches.append(best_hit)
        elif return_unknown and best_any_sim >= min_confidence * 0.5:
            matches.append(
                {
                    "entity_id": None,
                    "label": "unknown",
                    "type": "sound",
                    "recognition_type": "sound",
                    "confidence": best_any_sim,
                    "modality": "audio",
                    "threshold_used": None,
                }
            )
            best_version = active
            best_vector = None
        return {
            "matches": matches,
            "candidates": deduped,
            "vector": best_vector,
            "model_version": best_version if best_hit else None,
            "comparable": comparable,
        }
