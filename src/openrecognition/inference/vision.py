"""Face and visual re-ID (pets, objects)."""

from typing import Any

import numpy as np
from PIL import Image

from openrecognition.inference.session_pool import ModelSessionPool
from openrecognition.gallery import match
from openrecognition.gallery.match import (
    accept_threshold,
    is_close_call,
    rank_gallery_matches,
    runner_up_similarity,
)

VISUAL_DIM = 512
FACE_MODEL_VERSION = "face-heuristic-v2"
VISUAL_MODEL_VERSION = "visual-reid-heuristic-v2"

_PROJ_CACHE: dict[tuple[int, int], np.ndarray] = {}


def _image_to_array(data: bytes, *, max_side: int = 1024) -> np.ndarray:
    import io

    img = Image.open(io.BytesIO(data)).convert("RGB")
    if max_side and max(img.size) > max_side:
        img.thumbnail((max_side, max_side), Image.Resampling.BILINEAR)
    return np.array(img, dtype=np.float32) / 255.0


def _visual_projection(in_dim: int, seed: int) -> np.ndarray:
    key = (in_dim, seed)
    proj = _PROJ_CACHE.get(key)
    if proj is None:
        rng = np.random.default_rng(seed)
        proj = rng.standard_normal((VISUAL_DIM, in_dim), dtype=np.float32)
        proj /= np.linalg.norm(proj, axis=0, keepdims=True) + 1e-9
        _PROJ_CACHE[key] = proj
    return proj


def _extract_visual_features(pixels: np.ndarray) -> np.ndarray:
    h, w, _ = pixels.shape
    parts: list[np.ndarray] = []
    for c in range(3):
        channel = pixels[:, :, c].reshape(-1)
        parts.append(np.histogram(channel, bins=32, range=(0, 1))[0].astype(np.float32))
    grid = 4
    for gi in range(grid):
        for gj in range(grid):
            y0, y1 = gi * h // grid, (gi + 1) * h // grid
            x0, x1 = gj * w // grid, (gj + 1) * w // grid
            patch = pixels[y0:y1, x0:x1]
            if patch.size:
                parts.append(patch.mean(axis=(0, 1)).astype(np.float32))
            else:
                parts.append(np.zeros(3, dtype=np.float32))
    parts.append(pixels.mean(axis=(0, 1)).astype(np.float32))
    parts.append(pixels.std(axis=(0, 1)).astype(np.float32))
    return np.concatenate(parts, dtype=np.float32)


def heuristic_visual_embedding(pixels: np.ndarray, *, seed: int = 42) -> np.ndarray:
    feat = _extract_visual_features(pixels)
    emb = _visual_projection(feat.size, seed) @ feat
    norm = np.linalg.norm(emb)
    if norm > 1e-9:
        emb = emb / norm
    return emb.astype(np.float32)


def _crop_pixels(pixels: np.ndarray, bbox: list[float], *, margin: float = 0.05) -> np.ndarray:
    h, w = pixels.shape[:2]
    x1, y1, x2, y2 = bbox
    bw, bh = x2 - x1, y2 - y1
    x1 = max(0, int(x1 - bw * margin))
    y1 = max(0, int(y1 - bh * margin))
    x2 = min(w, int(x2 + bw * margin))
    y2 = min(h, int(y2 + bh * margin))
    if x2 <= x1 or y2 <= y1:
        return pixels
    return pixels[y1:y2, x1:x2]


def _largest_bbox(bboxes: list[list[float]]) -> list[float] | None:
    if not bboxes:
        return None
    best = bboxes[0]
    best_area = 0.0
    for bb in bboxes:
        area = (bb[2] - bb[0]) * (bb[3] - bb[1])
        if area > best_area:
            best_area = area
            best = bb
    return best


def _center_bbox(pixels: np.ndarray) -> list[float]:
    h, w = pixels.shape[:2]
    margin = 0.15
    return [w * margin, h * margin, w * (1 - margin), h * (1 - margin)]


def detect_animal_bbox(pixels: np.ndarray, pool: ModelSessionPool | None = None, policy=None) -> list[list[float]]:
    """YOLO pet crops when ONNX is available; else center-crop heuristic."""
    pets, _objects = detect_scene_boxes(
        pixels, pool, policy, include_pets=True, include_objects=False
    )
    return pets


def detect_scene_boxes(
    pixels: np.ndarray,
    pool: ModelSessionPool | None = None,
    policy=None,
    *,
    include_pets: bool = True,
    include_objects: bool = True,
) -> tuple[list[list[float]], list[list[float]]]:
    """Pet boxes and household-object boxes.

    When YOLO is loaded, pets and objects use their own class boxes. If a kind
    has no box, that kind falls back to the center crop so a close-up photo can
    still match. Objects are never scored from a pet box. Without YOLO, both
    kinds use the center crop so heuristic matching still works.
    """
    center = _center_bbox(pixels)
    if pool is not None and policy is not None:
        session = policy.get_session("animal_detector")
        if session is not None:
            from openrecognition.inference.yolo_detect import detect_scene_bboxes

            cfg = pool.onnx_config("animal_detector")
            hits = detect_scene_bboxes(
                session,
                pixels,
                input_size=int(cfg.get("input_size", 640)),
                conf_thres=float(cfg.get("conf_thres", 0.25)),
            )
            pets = [bbox for bbox, kind in hits if kind == "pet"] if include_pets else []
            objects = [bbox for bbox, kind in hits if kind == "object"] if include_objects else []
            if include_pets and not pets:
                pets = [center]
            # COCO has no lamp/mug-like class for every enrolled object. If YOLO
            # finds no household object, score the center crop instead of a pet box.
            if include_objects and not objects:
                objects = [center]
            return pets, objects
    pets = [center] if include_pets else []
    objects = [center] if include_objects else []
    return pets, objects


class VisionEngine:
    def __init__(self, pool: ModelSessionPool, policy: "InferencePolicy | None" = None):
        from openrecognition.inference.inference_policy import InferencePolicy

        self.pool = pool
        self.policy = policy or InferencePolicy(pool)
        self.face_model_version = self.current_face_model_version()
        self.visual_model_version = self.current_visual_model_version()
        self.last_face_fallback_warning: str | None = None
        self.last_visual_fallback_warning: str | None = None

    def current_face_model_version(self) -> str:
        return self.policy.effective_model_version("face_embedding", FACE_MODEL_VERSION)

    def current_visual_model_version(self) -> str:
        return self.policy.effective_model_version("visual_reid", VISUAL_MODEL_VERSION)

    def _detect_face_boxes(self, pixels: np.ndarray) -> list[list[float]]:
        det_session = self.policy.get_session("face_detector")
        if det_session is None:
            return []
        cfg = self.pool.onnx_config("face_detector")
        if str(cfg.get("backend", "scrfd")) == "yunet":
            from openrecognition.inference.yunet import detect_faces_yunet

            return detect_faces_yunet(
                det_session,
                pixels,
                input_size=(int(cfg.get("input_size", 640)), int(cfg.get("input_size", 640))),
                conf_thres=float(cfg.get("conf_thres", 0.6)),
            )
        from openrecognition.inference.scrfd import detect_faces_scrfd

        return detect_faces_scrfd(
            det_session,
            pixels,
            input_size=(int(cfg.get("input_size", 640)), int(cfg.get("input_size", 640))),
            conf_thres=float(cfg.get("conf_thres", 0.5)),
        )

    def inspect_image(self, image_bytes: bytes) -> dict[str, Any]:
        pixels = _image_to_array(image_bytes)
        gray = pixels.mean(axis=2)
        gy, gx = np.gradient(gray)
        sharpness = float(np.mean(np.sqrt(gx * gx + gy * gy)))
        boxes = self._detect_face_boxes(pixels)
        best = _largest_bbox(boxes)
        h, w = pixels.shape[:2]
        frac = 0.0
        if best is not None:
            frac = ((best[2] - best[0]) * (best[3] - best[1])) / max(1.0, float(w * h))
        return {
            "brightness": float(pixels.mean()),
            "sharpness": sharpness,
            "face_count": len(boxes),
            "face_frac": frac,
            "detector": self.policy.get_session("face_detector") is not None,
        }

    def _face_crop_pixels(self, pixels: np.ndarray, bbox: list[float] | None = None) -> np.ndarray:
        if bbox is None:
            bbox = _largest_bbox(self._detect_face_boxes(pixels))
        if bbox is not None:
            return _crop_pixels(pixels, bbox, margin=0.1)
        return pixels

    def _embed_face_session(
        self,
        pixels: np.ndarray,
        session,
        cfg: dict,
        bbox: list[float] | None = None,
    ) -> np.ndarray:
        from openrecognition.inference.onnx_embedding import embed_image_nchw

        crop = self._face_crop_pixels(pixels, bbox)
        return embed_image_nchw(
            session,
            crop,
            size=int(cfg.get("input_size", 112)),
            embed_dim=int(cfg["embed_dim"]) if cfg.get("embed_dim") else VISUAL_DIM,
            input_norm=str(cfg.get("input_norm", "insightface")),
        )

    def face_detector_loaded(self) -> bool:
        return self.policy.get_session("face_detector") is not None

    def face_targets(self, pixels: np.ndarray) -> list[list[float] | None]:
        """Boxes to score. ``None`` means embed the whole image (no detector)."""
        if not self.face_detector_loaded():
            return [None]
        return list(self._detect_face_boxes(pixels))

    def embed_face(self, image_bytes: bytes) -> np.ndarray:
        pixels = _image_to_array(image_bytes)
        self.face_model_version = self.current_face_model_version()
        self.last_face_fallback_warning = self.policy.fallback_warning("face_embedding")
        session = self.policy.get_session("face_embedding")
        if session is not None:
            return self._embed_face_session(pixels, session, self.pool.onnx_config("face_embedding"))
        return heuristic_visual_embedding(pixels, seed=43)

    def embed_face_target(self, image_bytes: bytes, bbox: list[float] | None = None) -> np.ndarray:
        pixels = _image_to_array(image_bytes)
        self.face_model_version = self.current_face_model_version()
        self.last_face_fallback_warning = self.policy.fallback_warning("face_embedding")
        session = self.policy.get_session("face_embedding")
        if session is not None:
            return self._embed_face_session(
                pixels, session, self.pool.onnx_config("face_embedding"), bbox=bbox
            )
        crop = self._face_crop_pixels(pixels, bbox) if bbox is not None else pixels
        return heuristic_visual_embedding(crop, seed=43)

    def embed_face_configured(
        self,
        image_bytes: bytes,
        *,
        session,
        cfg: dict,
        bbox: list[float] | None = None,
    ) -> np.ndarray:
        return self._embed_face_session(
            _image_to_array(image_bytes), session, cfg, bbox=bbox
        )

    def embed_visual(self, image_bytes: bytes, crop_bbox: list[float] | None = None) -> np.ndarray:
        pixels = _image_to_array(image_bytes)
        if crop_bbox:
            pixels = _crop_pixels(pixels, crop_bbox)
            if pixels.size == 0:
                pixels = _image_to_array(image_bytes)
        self.visual_model_version = self.current_visual_model_version()
        self.last_visual_fallback_warning = self.policy.fallback_warning("visual_reid")
        session = self.policy.get_session("visual_reid")
        if session is not None:
            return self._embed_visual_session(pixels, session, self.pool.onnx_config("visual_reid"))
        return heuristic_visual_embedding(pixels, seed=44)

    def _embed_visual_session(self, pixels: np.ndarray, session, cfg: dict) -> np.ndarray:
        backend = str(cfg.get("backend", "nchw"))
        size = int(cfg.get("input_size", 224))
        dim = int(cfg["embed_dim"]) if cfg.get("embed_dim") else VISUAL_DIM
        norm = str(cfg.get("input_norm", "imagenet"))
        if backend == "classifier":
            from openrecognition.inference.onnx_embedding import embed_image_classifier

            return embed_image_classifier(
                session, pixels, size=size, embed_dim=dim, input_norm=norm
            )
        if backend == "cls":
            from openrecognition.inference.onnx_embedding import embed_image_cls

            return embed_image_cls(session, pixels, size=size, embed_dim=dim, input_norm=norm)
        from openrecognition.inference.onnx_embedding import embed_image_nchw

        return embed_image_nchw(
            session, pixels, size=size, embed_dim=dim, input_norm=norm
        )

    def embed_visual_configured(
        self,
        image_bytes: bytes,
        crop_bbox: list[float] | None = None,
        *,
        session,
        cfg: dict,
    ) -> np.ndarray:
        pixels = _image_to_array(image_bytes)
        if crop_bbox:
            cropped = _crop_pixels(pixels, crop_bbox)
            if cropped.size:
                pixels = cropped
        return self._embed_visual_session(pixels, session, cfg)

    def match_gallery(
        self,
        vector: np.ndarray,
        gallery: list[dict],
        etypes: set[str],
        min_confidence: float,
        return_unknown: bool,
        recognition_type: str,
    ) -> list[dict]:
        best = None
        best_sim = -1.0
        best_any_sim = -1.0
        best_thresh = min_confidence
        accepted_scores: list[tuple[str, float]] = []
        for item in gallery:
            if item.get("type") not in etypes:
                continue
            if item["vector"].size != vector.size:
                continue
            sim = match.cosine_similarity(vector, item["vector"])
            if sim > best_any_sim:
                best_any_sim = sim
            thresh = accept_threshold(item, min_confidence)
            if sim >= thresh:
                accepted_scores.append((str(item["id"]), sim))
            if sim >= thresh and sim > best_sim:
                best_sim = sim
                best = item
                best_thresh = thresh
        results = []
        close = bool(
            best
            and is_close_call(
                best_sim,
                runner_up_similarity(accepted_scores, str(best["id"])),
            )
        )
        if best and not close:
            results.append(
                {
                    "entity_id": best["id"],
                    "label": best["label"],
                    "type": best["type"],
                    "recognition_type": recognition_type,
                    "confidence": best_sim,
                    "modality": "image",
                    "threshold_used": best_thresh,
                }
            )
        elif return_unknown and best_any_sim >= min_confidence * 0.5:
            if "object" in etypes and "pet" not in etypes:
                unknown_type = "object"
            elif "pet" in etypes:
                unknown_type = "pet"
            else:
                unknown_type = "person"
            results.append(
                {
                    "entity_id": None,
                    "label": "unknown",
                    "type": unknown_type,
                    "recognition_type": recognition_type,
                    "confidence": best_any_sim,
                    "modality": "image",
                }
            )
        return results

    def _version_groups(self, gallery: list[dict], etypes: set[str], active: str) -> dict[str, list[dict]]:
        groups: dict[str, list[dict]] = {}
        for item in gallery:
            if item.get("type") not in etypes:
                continue
            version = str(item.get("model_version") or active)
            groups.setdefault(version, []).append(item)
        return groups

    def _best_match(self, found: list[dict]) -> dict | None:
        accepted = [item for item in found if item.get("entity_id")]
        if accepted:
            return max(accepted, key=lambda item: item["confidence"])
        unknowns = [item for item in found if not item.get("entity_id")]
        if unknowns:
            return max(unknowns, key=lambda item: item["confidence"])
        return None

    def _embed_face_version(
        self,
        image_bytes: bytes,
        version: str,
        active: str,
        alternates: dict,
        bbox: list[float] | None,
    ):
        if version == active:
            return self.embed_face_target(image_bytes, bbox)
        embedder = alternates.get(version)
        if embedder is None:
            return None
        try:
            return embedder(image_bytes, bbox)
        except TypeError:
            return embedder(image_bytes)

    def _reject_close_winner(
        self,
        winner: dict | None,
        candidates: list[dict],
        return_unknown: bool,
        recognition_type: str,
        unknown_type: str,
    ) -> dict | None:
        if not winner or not winner.get("entity_id"):
            return winner
        accepted = [
            (str(item.get("entity_id")), float(item.get("confidence") or 0.0))
            for item in candidates
            if item.get("accepted") and item.get("entity_id")
        ]
        if not is_close_call(
            float(winner["confidence"]),
            runner_up_similarity(accepted, str(winner["entity_id"])),
        ):
            return winner
        if not return_unknown:
            return None
        return {
            "entity_id": None,
            "label": "unknown",
            "type": unknown_type,
            "recognition_type": recognition_type,
            "confidence": winner["confidence"],
            "modality": "image",
        }

    def _match_face_versions(
        self,
        image_bytes: bytes,
        gallery: list[dict],
        min_confidence: float,
        return_unknown: bool,
        include_candidates: bool,
        alternates: dict,
        entities: list[dict],
        candidates: list[dict],
        notes: list[str],
        learn_hits: list[dict] | None,
    ) -> None:
        active = self.current_face_model_version()
        groups = self._version_groups(gallery, {"person"}, active)
        pixels = _image_to_array(image_bytes)
        targets = self.face_targets(pixels)
        if not groups:
            self.embed_face(image_bytes)
            return
        if not targets:
            notes.append("No face was found in this photo.")
            return
        for bbox in targets:
            found: list[dict] = []
            face_candidates: list[dict] = []
            active_vector = None
            for version, rows in groups.items():
                vector = self._embed_face_version(
                    image_bytes, version, active, alternates, bbox
                )
                if vector is None:
                    continue
                if version == active:
                    active_vector = vector
                found.extend(
                    self.match_gallery(
                        vector,
                        rows,
                        {"person"},
                        min_confidence,
                        return_unknown,
                        "face",
                    )
                )
                ranked = rank_gallery_matches(
                    vector,
                    rows,
                    {"person"},
                    min_confidence,
                    "face",
                    "image",
                )
                face_candidates.extend(ranked)
                if include_candidates:
                    candidates.extend(ranked)
            winner = self._reject_close_winner(
                self._best_match(found),
                face_candidates,
                return_unknown,
                "face",
                "person",
            )
            if winner:
                if bbox is not None:
                    winner = {**winner, "bbox": list(bbox)}
                entities.append(winner)
                if (
                    learn_hits is not None
                    and winner.get("entity_id")
                    and active_vector is not None
                ):
                    learn_hits.append(
                        {
                            "entity_id": winner["entity_id"],
                            "confidence": winner["confidence"],
                            "vector": active_vector,
                            "model_version": active,
                            "candidates": face_candidates,
                        }
                    )

    def _match_visual_versions(
        self,
        image_bytes: bytes,
        boxes: list,
        gallery: list[dict],
        etype: str,
        recognition_type: str,
        min_confidence: float,
        return_unknown: bool,
        include_candidates: bool,
        alternates: dict,
        entities: list[dict],
        candidates: list[dict],
        pipelines: list[str],
    ) -> None:
        active = self.current_visual_model_version()
        groups = self._version_groups(gallery, {etype}, active)
        if not groups or not boxes:
            return
        usable = {
            version: rows
            for version, rows in groups.items()
            if version == active or version in alternates
        }
        if not usable:
            return
        pipelines.append("pet" if etype == "pet" else "object")
        for bbox in boxes:
            found: list[dict] = []
            box_candidates: list[dict] = []
            for version, rows in usable.items():
                if version == active:
                    vector = self.embed_visual(image_bytes, bbox)
                else:
                    vector = alternates[version](image_bytes, bbox)
                found.extend(
                    self.match_gallery(
                        vector,
                        rows,
                        {etype},
                        min_confidence,
                        return_unknown,
                        recognition_type,
                    )
                )
                ranked = rank_gallery_matches(
                    vector,
                    rows,
                    {etype},
                    min_confidence,
                    recognition_type,
                    "image",
                )
                box_candidates.extend(ranked)
                if include_candidates:
                    candidates.extend(ranked)
            winner = self._reject_close_winner(
                self._best_match(found),
                box_candidates,
                return_unknown,
                recognition_type,
                etype,
            )
            if winner:
                winner = {**winner, "bbox": list(bbox)}
                entities.append(winner)

    def recognize_image(
        self,
        image_bytes: bytes,
        gallery: list[dict],
        include_faces: bool = True,
        include_pets: bool = True,
        include_objects: bool = True,
        min_confidence: float = 0.75,
        return_unknown: bool = True,
        *,
        include_candidates: bool = False,
        face_alternates: dict | None = None,
        visual_alternates: dict | None = None,
        learn_hits: list[dict] | None = None,
    ) -> tuple[list[dict], dict | None]:
        entities: list[dict] = []
        pipelines: list[str] = []
        candidates: list[dict] = []
        notes: list[str] = []

        if include_faces:
            pipelines.append("face")
            self._match_face_versions(
                image_bytes,
                gallery,
                min_confidence,
                return_unknown,
                include_candidates,
                face_alternates or {},
                entities,
                candidates,
                notes,
                learn_hits,
            )

        pixels = _image_to_array(image_bytes)
        if include_pets or include_objects:
            pet_boxes, object_boxes = detect_scene_boxes(
                pixels,
                self.pool,
                self.policy,
                include_pets=include_pets,
                include_objects=include_objects,
            )
            center = _center_bbox(pixels)
            if include_pets:
                pet_fallback = pet_boxes == [center]
                self._match_visual_versions(
                    image_bytes,
                    pet_boxes,
                    gallery,
                    "pet",
                    "pet_identity",
                    min_confidence,
                    return_unknown and not pet_fallback,
                    include_candidates,
                    visual_alternates or {},
                    entities,
                    candidates,
                    pipelines,
                )
            if include_objects:
                object_fallback = object_boxes == [center]
                self._match_visual_versions(
                    image_bytes,
                    object_boxes,
                    gallery,
                    "object",
                    "object_identity",
                    min_confidence,
                    return_unknown and not object_fallback,
                    include_candidates,
                    visual_alternates or {},
                    entities,
                    candidates,
                    pipelines,
                )

        entities[:] = _dedupe_entities(entities)

        diagnostics = None
        if include_candidates:
            if not gallery:
                notes.append("Gallery is empty — enroll identities first.")
            elif not candidates:
                notes.append(
                    "No gallery embeddings matched the embedding size for the pipelines that ran."
                )
            else:
                candidates.sort(key=lambda x: -x["confidence"])
                seen: set[str] = set()
                deduped: list[dict] = []
                for c in candidates:
                    key = f"{c['entity_id']}:{c['recognition_type']}"
                    if key in seen:
                        continue
                    seen.add(key)
                    deduped.append(c)
                candidates = deduped[:12]
            diagnostics = {
                "pipelines": pipelines,
                "candidates": candidates,
                "notes": notes,
            }
        elif notes:
            diagnostics = {"pipelines": pipelines, "candidates": [], "notes": notes}
        return entities, diagnostics


def _dedupe_entities(entities: list[dict]) -> list[dict]:
    """Keep the strongest hit per identity. Unknown faces stay per box."""
    best_known: dict[tuple[str, str], dict] = {}
    unknowns: list[dict] = []
    other: list[dict] = []
    for item in entities:
        entity_id = item.get("entity_id")
        if entity_id:
            key = (str(entity_id), str(item.get("recognition_type")))
            previous = best_known.get(key)
            if previous is None or item["confidence"] > previous["confidence"]:
                best_known[key] = item
        elif item.get("label") == "unknown":
            unknowns.append(item)
        else:
            other.append(item)
    known = sorted(best_known.values(), key=lambda item: -item["confidence"])
    unknowns.sort(key=lambda item: -item["confidence"])
    return known + unknowns + other
