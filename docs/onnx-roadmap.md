# ONNX roadmap

Model packs are gone. The running catalog, the active model in each category, and per-model settings live in the database. See [models.md](models.md).

This plan turns OpenRecognition from **heuristic embeddings** into **real ONNX Runtime inference**, matching the [architecture plan](../.cursor/plans/openrecognition_architecture_bedb9ae6.plan.md).

## Will ONNX improve recognition speed?

**Sometimes, but that is not the main win.**

| Stage | Heuristics today | With int8 ONNX (edge pack) |
|-------|------------------|----------------------------|
| **Audio gate** | Very fast (~1–5 ms), unreliable | Silero VAD: often **5–20 ms** on Pi-class CPU — similar order, **much better** speech vs noise |
| **Speaker embed** | Fast (~5–15 ms), not speaker-ID | ECAPA / WeSpeaker-small: **50–200+ ms** per 2–5 s clip on Pi; **10–50 ms** on a NUC |
| **Face / re-ID** | Fast (~5–20 ms), not identity | MobileFaceNet / small re-ID: **15–80 ms** per crop depending on hardware |
| **Gallery match** | Sub-millisecond | Unchanged (cosine on vectors) |

**Takeaways:**

1. **Accuracy** is why we ship ONNX — real speaker/face/pet discrimination, not random projections.
2. **Gate-only** (`POST /v1/audio/gate`) can stay **low latency** with Silero; that matches the Assist “abort early” use case.
3. **Full identify** (gate + embed + match) will often be **slower than heuristics** on a Pi, but still acceptable if you use small int8 models, warm ORT sessions, and short clips.
4. ORT session **reuse** (already in `ModelSessionPool`) avoids the big cost of reloading models; optional **idle unload** trades RAM for a one-time reload penalty.

Benchmark with `tools/bench.py` before and after each model lands.

---

## Phases

### Phase 0 — Plumbing (this PR)

- [x] Roadmap doc (this file)
- [ ] `inference/onnx_helpers.py` — run session, L2-normalize embeddings, manifest lookup
- [ ] Extend `model-pack.yaml` with per-model `onnx` metadata (version string, I/O hints)
- [ ] Fix engines to **call ONNX when `.onnx` exists**, not heuristics
- [x] `tools/download_models.py` — Silero VAD + WeSpeaker ResNet34 speaker embedder
- [ ] Tests: gate path with/without ONNX (skip if model missing)

### Phase 1 — Audio (edge pack)

| File | Model | Role | Status |
|------|-------|------|--------|
| `silero_vad.onnx` | [Silero VAD](https://github.com/snakers4/silero-vad) | Gate | Done |
| `speaker_embedding.onnx` | [WeSpeaker ResNet34](https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34) | Speaker ID (256-dim fbank) | Done |
| `audio_gate_classifier.onnx` | ESC-50 / YAMNet distilled (optional) | `music` / `noise` reasons | Done |

```bash
openrecognition models list
openrecognition models download
# or: python tools/download_models.py
```

Sources: Silero from **GitHub**; WeSpeaker speaker model from **Hugging Face**. See [models.md](models.md).

**Important:** Speaker embeddings change when switching heuristic ↔ ONNX. Re-enroll voices after enabling WeSpeaker.

Deliverables: `wespeaker-resnet34-v1` model version, `kaldi-native-fbank` runtime dep, re-enroll note in docs.

### Phase 2 — Vision (edge / standard) — Done

| File | Model | Role | Status |
|------|-------|------|--------|
| `face_detector.onnx` | SCRFD-500M | Face bbox | Done |
| `face_embedding.onnx` | w600k_mbf (MobileFace) | People (512-dim) | Done |
| `animal_detector.onnx` | YOLO11n | Pet/object crop | Done |
| `visual_reid.onnx` | MobileNetV2 int8 | Pet/object features (1000-dim) | Done |

```bash
openrecognition models download --only face_detector,face_embedding,animal_detector,visual_reid
```

Re-enroll face and pet/object identities after switching from heuristics to ONNX.

### Phase 3 — Export & CI

- [ ] Export and quantize ONNX from PyTorch (dev-only deps)
- [ ] Golden WAV/PNG fixtures + regression thresholds in CI
- [ ] arm64 bench job; publish p50/p95 in README

### Phase 4 — Pack polish

- [ ] `standard` / `home` weight sets
- [ ] `MODEL_VERSION_MISMATCH` on recognize when enrollment pack ≠ runtime pack
- [x] Optional CUDA EP when GPU present (optional `-cuda` image)

---

## Model manifest contract

Each pack’s `model-pack.yaml` lists models and optional `onnx` blocks:

```yaml
models:
  silero_vad:
    file: silero_vad.onnx
    version: silero-vad-v4
  speaker_embedding:
    file: speaker_embedding.onnx
    version: wespeaker-small-int8
    onnx:
      sample_rate: 16000
      min_samples: 4800
      embed_dim: 192
```

Runtime reads this via `ModelSessionPool.manifest` so engines stay thin.

---

## Inference backend (user choice)

| Mode | Behavior |
|------|----------|
| **auto** (default) | Use ONNX when `*.onnx` exists in the active pack; otherwise heuristics |
| **onnx** | Prefer ONNX; fall back to heuristics with a warning if a file is missing |
| **heuristic** | Never load ONNX (useful for fast dev, tests, or broken weights) |

Configure via:

- Environment: `OPENRECOGNITION_INFERENCE_BACKEND=auto|onnx|heuristic`
- Admin API / Web UI: **Settings → Recognition → Inference backend**
- Persists in `data/runtime_settings.json` (hot-reload; no restart)

`GET /health` and recognize responses include `inference` / `meta.inference_*` so clients can see what ran.

## Operator workflow

```bash
# Download default edge models (Silero first; others as they land)
python tools/download_models.py

# Or place *.onnx manually under the models directory
export OPENRECOGNITION_MODELS_DIR=./models
export OPENRECOGNITION_INFERENCE_BACKEND=auto   # or onnx | heuristic
openrecognition serve

curl http://127.0.0.1:8080/health   # check inference.requested and models
```

---

## Risks

| Risk | Mitigation |
|------|------------|
| Embedding dim change breaks gallery | Bump `model_version`; reject cross-version match |
| Pi too slow for full pipeline | Document `mode=gate` for Assist; identify on NUC/standard pack |
| Large git binaries | Download script + release artifacts, not committed weights (optional LFS later) |
