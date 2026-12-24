"""Video enrollment and recognition orchestration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from openrecognition.inference.video_demux import (
    VideoDecodeError,
    extract_audio_wav,
    parse_video_modalities,
    sample_frames,
    sample_frames_covering,
    validate_video_clip,
)
from openrecognition.models.schemas import EntityResult

if TYPE_CHECKING:
    from openrecognition.app_state import AppState


def _limits(state: "AppState") -> dict[str, Any]:
    return state.video_limits()


def _visual_modalities(etype: str, mods: set[str]) -> bool:
    if etype in ("pet", "object"):
        return True
    return "face" in mods or "visual" in mods


def _audio_modalities(etype: str, mods: set[str]) -> bool:
    if etype == "sound":
        return True
    if etype == "person":
        return "audio" in mods or "voice" in mods
    return False


def _max_enrollment_frames(etype: str) -> int:
    return 8 if etype in ("pet", "object") else 6


def process_video_enrollment(
    state: "AppState",
    etype: str,
    data: bytes,
    *,
    video_modalities: str | None = None,
) -> list[tuple[bytes, str, str, str, float | None]]:
    """Return list of (media_bytes, kind, vec_source_kind, modality, timestamp_sec).

    Each item is one embedding sample to store. media_bytes is the bytes stored if retention=keep.
    vec_source_kind is 'audio' or 'image' for embedding path.
    timestamp_sec is set for frame samples, None for audio.
    """
    limits = _limits(state)
    validate_video_clip(
        data,
        max_duration_sec=float(limits["enrollment_max_sec"]),
        max_bytes=int(limits["max_upload_bytes"]),
    )
    mods = parse_video_modalities(video_modalities)
    if etype in ("pet", "object"):
        mods = {"visual"}
    elif etype == "sound":
        mods = {"audio"}

    out: list[tuple[bytes, str, str, str, float | None]] = []

    if _audio_modalities(etype, mods):
        try:
            wav = extract_audio_wav(data)
            from openrecognition.inference.audio_gate import load_wav_pcm

            load_wav_pcm(wav)
            out.append((wav, "audio", "audio", "audio", None))
        except VideoDecodeError:
            if etype == "sound":
                raise
        except Exception:
            if etype == "sound":
                raise VideoDecodeError("No usable audio track in video clip.") from None

    if _visual_modalities(etype, mods):
        frames = sample_frames(data, fps=3.0, max_frames=_max_enrollment_frames(etype))
        step = max(1, len(frames) // _max_enrollment_frames(etype))
        picked = frames[::step][:_max_enrollment_frames(etype)]
        for frame in picked:
            out.append((frame.jpeg_bytes, "image", "image", "image", frame.timestamp_sec))

    if not out:
        raise VideoDecodeError(
            "No usable face, visual, or audio content found in the video clip."
        )
    return out


def fuse_person_entities(entities: list[EntityResult]) -> list[EntityResult]:
    """Collapse agreeing voice and face hits for the same person into one result."""
    speakers: dict[str, EntityResult] = {}
    faces: dict[str, EntityResult] = {}
    rest: list[EntityResult] = []
    for item in entities:
        if (
            item.recognition_type == "speaker"
            and item.entity_id
            and item.label != "unknown"
        ):
            previous = speakers.get(item.entity_id)
            if previous is None or item.confidence > previous.confidence:
                speakers[item.entity_id] = item
        elif (
            item.recognition_type == "face"
            and item.entity_id
            and item.label != "unknown"
        ):
            previous = faces.get(item.entity_id)
            if previous is None or item.confidence > previous.confidence:
                faces[item.entity_id] = item
        else:
            rest.append(item)

    fused: list[EntityResult] = []
    used: set[str] = set()
    for entity_id, face in faces.items():
        speaker = speakers.get(entity_id)
        if speaker is None:
            continue
        used.add(entity_id)
        time_range = face.time_range or speaker.time_range
        fused.append(
            EntityResult(
                entity_id=entity_id,
                label=face.label,
                type="person",
                recognition_type="person",
                confidence=max(face.confidence, speaker.confidence),
                modality="video",
                threshold_used=face.threshold_used or speaker.threshold_used,
                time_range=time_range,
                bbox=face.bbox,
                attributes={
                    "fused": True,
                    "face_confidence": face.confidence,
                    "speaker_confidence": speaker.confidence,
                },
            )
        )
    for entity_id, speaker in speakers.items():
        if entity_id not in used:
            rest.append(speaker)
    for entity_id, face in faces.items():
        if entity_id not in used:
            rest.append(face)
    return fused + rest


def recognize_video_bytes(
    state: "AppState",
    data: bytes,
    *,
    min_confidence: float,
    return_unknown: bool,
    video_modalities: str | None = None,
    dry_run: bool = False,
    max_duration_sec: float | None = None,
    include_candidates: bool = False,
    candidates_out: list[dict] | None = None,
) -> tuple[list[EntityResult], str | None, str | None, dict[str, float] | None, list[str]]:
    """Returns entities, gate, reason, scores, notes."""
    limits = _limits(state)
    duration_cap = (
        float(limits["recognize_sync_max_sec"])
        if max_duration_sec is None
        else float(max_duration_sec)
    )
    validate_video_clip(
        data,
        max_duration_sec=duration_cap,
        max_bytes=int(limits["max_upload_bytes"]),
    )
    mods = parse_video_modalities(video_modalities)
    entities: list[EntityResult] = []
    notes: list[str] = []
    gate_value: str | None = None
    reason: str | None = None
    scores: dict[str, float] | None = None
    from openrecognition.inference.alternates import (
        face_alternates,
        speaker_alternates,
        visual_alternates,
    )

    audio_gallery = state.gallery.get_embeddings_for_match(modality="audio")
    image_gallery = state.gallery.get_embeddings_for_match(modality="image")
    speaker_block = state.inference_policy.identity_blocked("speaker_embedding")
    face_block = state.inference_policy.identity_blocked("face_embedding")
    visual_block = state.inference_policy.identity_blocked("visual_reid")
    if speaker_block:
        notes.append(speaker_block)
    if face_block:
        notes.append(face_block)
    if visual_block:
        notes.append(visual_block)

    if "audio" in mods or "voice" in mods:
        try:
            wav = extract_audio_wav(data)
            gate = state.gate.run(wav)
            gate_value = gate.gate
            reason = gate.reason
            scores = gate.scores
            if (
                gate.gate == "accept"
                and not speaker_block
                and state.feature_flags.get("biometrics.speaker_enabled", True)
            ):
                from openrecognition.inference.audio_gate import load_wav_pcm

                audio, sr = load_wav_pcm(wav)
                outcome = state.speaker.match_retained(
                    wav,
                    audio_gallery,
                    min_confidence,
                    return_unknown,
                    alternates=speaker_alternates(state, audio_gallery),
                )
                if candidates_out is not None:
                    candidates_out.extend(outcome["candidates"])
                for m in outcome["matches"]:
                    e = EntityResult(**m)
                    e.time_range = [0.0, len(audio) / sr]
                    e.modality = "audio"
                    entities.append(e)
                if (
                    not dry_run
                    and outcome["matches"]
                    and outcome["matches"][0].get("entity_id")
                    and outcome["matches"][0].get("label") != "unknown"
                    and outcome["model_version"] == state.speaker.current_model_version()
                    and outcome["vector"] is not None
                ):
                    from openrecognition.gallery.learn import maybe_learn_voice

                    maybe_learn_voice(
                        state.gallery,
                        outcome["matches"][0]["entity_id"],
                        outcome["vector"],
                        state.speaker.current_model_version(),
                        confidence=float(outcome["matches"][0].get("confidence") or 0.0),
                        candidates=outcome["candidates"],
                        gate_accepted=True,
                        dry_run=False,
                        media=wav,
                        keep_media=state.settings.enrollment_media_retention == "keep",
                    )
            elif gate.gate != "accept":
                notes.append("Audio gate rejected — speaker matching skipped.")
            from openrecognition.api.routes.recognize import match_enrolled_sounds

            sound_hits, sound_candidates = match_enrolled_sounds(
                state,
                wav,
                min_confidence,
                return_unknown,
                include_candidates=include_candidates,
            )
            entities.extend(sound_hits)
            if candidates_out is not None:
                candidates_out.extend(sound_candidates)
            if state.default_include_sound_events:
                from openrecognition.inference.sound_events import classify_sound_events

                session = state.inference_policy.get_session("audio_gate_classifier")
                entities.extend(classify_sound_events(wav, session=session))
        except VideoDecodeError as exc:
            notes.append(str(exc))

    if "face" in mods or "visual" in mods:
        try:
            max_frames = (
                24
                if duration_cap <= float(limits["recognize_sync_max_sec"])
                else 48
            )
            frames = sample_frames_covering(data, max_frames=max_frames)
            include_faces = (
                state.feature_flags.get("biometrics.face_enabled", True) and not face_block
            )
            include_pets = (
                state.feature_flags.get("biometrics.pet_enabled", True) and not visual_block
            )
            include_objects = not visual_block
            seen: dict[str, EntityResult] = {}
            face_learn: dict[str, dict] = {}
            for frame in frames:
                learn_hits: list[dict] = []
                raw, diag = state.vision.recognize_image(
                    frame.jpeg_bytes,
                    image_gallery,
                    include_faces=include_faces,
                    include_pets=include_pets,
                    include_objects=include_objects,
                    min_confidence=min_confidence,
                    return_unknown=return_unknown,
                    include_candidates=include_candidates,
                    face_alternates=face_alternates(state, image_gallery),
                    visual_alternates=visual_alternates(state, image_gallery),
                    learn_hits=learn_hits,
                )
                if candidates_out is not None and diag:
                    candidates_out.extend(diag.get("candidates") or [])
                span = 1.0 / 3.0
                for ent in raw:
                    entity_id = ent.get("entity_id") or ""
                    label = ent["label"]
                    key = f"{ent['recognition_type']}:{entity_id or label}"
                    ts_end = frame.timestamp_sec + span
                    existing = seen.get(key)
                    conf = ent["confidence"]
                    if existing is None or conf > existing.confidence:
                        seen[key] = EntityResult(
                            **ent,
                            time_range=[frame.timestamp_sec, ts_end],
                            modality="image",
                        )
                for hit in learn_hits:
                    previous = face_learn.get(hit["entity_id"])
                    if previous is None or hit["confidence"] > previous["confidence"]:
                        face_learn[hit["entity_id"]] = {**hit, "media": frame.jpeg_bytes}
            entities.extend(seen.values())
            if not dry_run:
                from openrecognition.gallery.learn import maybe_learn_face

                for hit in face_learn.values():
                    maybe_learn_face(
                        state.gallery,
                        hit["entity_id"],
                        hit["vector"],
                        hit["model_version"],
                        confidence=float(hit["confidence"]),
                        candidates=hit["candidates"],
                        dry_run=False,
                        media=hit.get("media"),
                        keep_media=state.settings.enrollment_media_retention == "keep",
                    )
            if not seen and frames:
                notes.append(
                    "Frames were sampled but no faces, pets, or objects matched in the gallery."
                )
        except VideoDecodeError as exc:
            notes.append(str(exc))

    entities = fuse_person_entities(entities)
    if not entities and not notes:
        notes.append("No matches found in the selected video segment.")

    return entities, gate_value, reason, scores, notes
