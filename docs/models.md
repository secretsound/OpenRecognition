# Model downloads

OpenRecognition does **not** commit ONNX weight files to git (see `.gitignore`). At runtime it uses:

1. **Downloaded ONNX** when the file is in the models directory (in the container, `/models`) and the inference backend is `auto` or `onnx`
2. **Built-in heuristics** otherwise (fast, lower accuracy)

One model is active in each category. Downloading a heavier model keeps the lighter file. **Use** switches the category. The console suggests the heaviest model the detected machine can run. Older folders named `edge`, `standard`, `home`, or `pro` are still searched so an existing download keeps working.

## Where files come from

| Model file | Role | Source | URL host |
|------------|------|--------|----------|
| `silero_vad.onnx` | Audio gate (speech vs noise) | [Silero VAD](https://github.com/snakers4/silero-vad) | **GitHub** |
| `speaker_campplus.onnx` | Speaker ID (512-dim, Pi) | [WeSpeaker CAM++](https://huggingface.co/Wespeaker/wespeaker-voxceleb-campplus) | **Hugging Face** |
| `speaker_embedding.onnx` | Speaker ID (256-dim ResNet34) | [WeSpeaker ResNet34](https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34) | **Hugging Face** |
| `speaker_resnet293.onnx` | Speaker ID (256-dim ResNet293-LM) | [WeSpeaker ResNet293-LM](https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet293-LM) | **Hugging Face** |
| `audio_gate_classifier.onnx` | Gate reject reasons (YAMNet) | [yamnet-onnx](https://huggingface.co/zeropointnine/yamnet-onnx) | **Hugging Face** |
| `face_detector.onnx` | Face bounding boxes (SCRFD-500M) | [face-reidentification](https://github.com/yakhyo/face-reidentification) | **GitHub** |
| `face_embedding.onnx` | Face ID (512-dim MobileFace) | [face-reidentification](https://github.com/yakhyo/face-reidentification) | **GitHub** |
| `face_w600k_r50.onnx` | Face ID (512-dim ResNet50) | [face-reidentification](https://github.com/yakhyo/face-reidentification) | **GitHub** |
| `animal_detector.onnx` | Pet/object crops (YOLO11n) | [Ultralytics assets](https://github.com/ultralytics/assets) | **GitHub** |
| `visual_reid.onnx` | Pet/object features (MobileNetV2 int8) | [ONNX Model Zoo](https://huggingface.co/onnxmodelzoo/mobilenetv2-12-int8) | **Hugging Face** |

## Download process

### Web UI (admin)

Open **Models** in the sidebar (admin users only):

- See catalog, on-disk status, and file sizes
- When this process can see an NVIDIA GPU, a memory bar shows loaded models, idle models, other GPU use, and free space
- **Download suggested** for this machine, or **Download** / **Re-download** one model
- **Use** switches the active model in a category. The page warns when saved enrollments were made with a different model
- **Settings** changes the adjustable knobs (speech threshold, max seconds, detection score). The file contract stays fixed
- **Remove** a file from disk
- **Reload runtime** after changes (unloads ORT sessions)
- Set **Inference backend** (`auto` / `onnx` / `heuristic`)

### CLI (recommended)

```bash
# List what can be downloaded and where it comes from
openrecognition models list

# Download the catalog into the models directory
openrecognition models download

# One model at a time
openrecognition models download --only silero_vad
openrecognition models download --only speaker_embedding
openrecognition models download --only face_detector,face_embedding,animal_detector,visual_reid

# See what is on disk
openrecognition models status

# Force re-download
openrecognition models download --force
```

Uses `OPENRECOGNITION_MODELS_DIR` from the environment (same as the API). `OPENRECOGNITION_MODEL_PACKS_DIR` is still searched for older downloads.

### Script (equivalent)

```bash
python tools/download_models.py --list
python tools/download_models.py
python tools/download_models.py --only speaker_embedding
```

### Docker / first deploy

Weights are **not** downloaded automatically on container start (keeps images small and startup fast). After first boot:

```bash
docker compose exec openrecognition openrecognition models download
docker compose restart openrecognition
```

Or download on the host into a mounted volume:

```bash
python tools/download_models.py
```

## HTTP API (admin scope)

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/v1/admin/models` | Catalog, hardware, and on-disk status |
| `PUT` | `/v1/admin/models/hardware` | Body: `{ "tier": "pi" }` or `{ "tier": null }` |
| `POST` | `/v1/admin/models/download` | Body: `{ "keys": ["silero_vad"], "force": false }` |
| `POST` | `/v1/admin/models/active` | Body: `{ "category": "voice_match", "key": "speaker_embedding" }` |
| `PATCH` | `/v1/admin/models/{key}/settings` | Body: `{ "overrides": { "max_seconds": 8 } }` |
| `POST` | `/v1/admin/models/{key}/settings/reset` | Drop operator tweaks for that model |
| `DELETE` | `/v1/admin/models/{key}` | Remove ONNX file from disk |

## Verify

```bash
curl http://127.0.0.1:8080/health
# "models" should list silero_vad / speaker_embedding as onnx, not only heuristic

openrecognition models status --json
```

## Inference backend

Downloading ONNX does not force its use. Set:

- `OPENRECOGNITION_INFERENCE_BACKEND=auto` (default) — ONNX when present
- `heuristic` — skip ONNX even if downloaded
- `onnx` — prefer ONNX; warn and fall back if a file is missing

See [onnx-roadmap.md](onnx-roadmap.md).

## After a model change

Each sample stores the model version that created it. After you switch models, older samples keep matching with the model that saved them, as long as that file is still on disk. The console marks those profiles **Needs new samples**. Add fresh photos or clips so new matches use the current model. If the old file is gone, those samples cannot match until you add new ones.

## Licenses

Check each upstream project before redistribution. The console asks before a download when the label is non-commercial or AGPL. InsightFace weights (face detector, MobileFace, w600k ResNet50) are non-commercial research. YOLO11n is AGPL-3.0. WeSpeaker, Silero, and the pet embedder in the catalog are permissive.
