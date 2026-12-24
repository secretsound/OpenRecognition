# Deployment

The console labels the machine Raspberry Pi, Mini PC, or Desktop from CPU count and memory. A container memory limit or CPU quota counts, so a 2-CPU slice of a NAS is treated as 2 cores. Each model records the smallest machine it is aimed at. The suggestion is the heaviest model that still fits. You can override the label when the container sees less memory than the host.

The default container image runs ONNX Runtime on CPU. Hosts with an NVIDIA GPU can pull the optional `-cuda` image and pass `--gpus all`; see the [container guide](../docker/README.md). Automatic inference threads use up to four of the cores available to the container. On a Pi-class memory size, unused models unload after 10 idle minutes unless you set a different value.

| Machine | Rough size | Suggested voice model | Suggested face model |
|---------|------------|------------------------|----------------------|
| Raspberry Pi | About 6 GB, or a small ARM board | WeSpeaker CAM++ | MobileFace |
| Mini PC | Up to 16 GB | WeSpeaker ResNet34 | w600k ResNet50 |
| Desktop | Larger | WeSpeaker ResNet293-LM | w600k ResNet50 |

Without a downloaded file, built-in heuristics are used. New downloads go in the models directory. Folders left from an older install (`edge`, `standard`, `home`, `pro`) are still searched.

## Persistent directories

The container keeps two directories, and either one can be a NAS share or other host path. The paths inside the container stay `/data` and `/models`.

| Mount | Contents |
|-------|----------|
| `/data` | Gallery, API key, admin password |
| `/models` | Downloaded ONNX weights |

`docker compose up` uses named volumes for both. Point one or both at a share:

```bash
OPENRECOGNITION_DATA_PATH=/mnt/nas/openrecognition/data \
OPENRECOGNITION_MODELS_PATH=/mnt/nas/openrecognition/models \
docker compose up
```

Downloads from the web console go to `/models`, so they survive a new container. Files already on the share are left in place.

## Release images

Publishing a GitHub release runs [`.github/workflows/release-image.yml`](../.github/workflows/release-image.yml). It checks out that release tag, builds [`docker/Dockerfile.edge`](../docker/Dockerfile.edge), waits until `/health/live` answers, then pushes the image to GitHub Container Registry as `ghcr.io/<owner>/<repo>`.

| Tag | When it moves |
|-----|----------------|
| `0.1.0` | That release. The Git tag may be `0.1.0` or `v0.1.0`. |
| `0.1` | The newest release on that minor line. |
| `latest` | Stable releases. A pre-release such as `0.2.0-rc.1` is published only under that version tag. |

The default image is `linux/amd64` and `linux/arm64`. `OPENRECOGNITION_MODELS_DIR` defaults to `/models`. A separate [CUDA image workflow](../.github/workflows/cuda-image.yml) publishes `linux/amd64` tags ending in `-cuda`.

```bash
docker pull ghcr.io/<owner>/<repo>:0.1.0
OPENRECOGNITION_IMAGE=ghcr.io/<owner>/<repo>:0.1.0 docker compose up
```

The workflow file has to be on the default branch before the release is published. It authenticates with `GITHUB_TOKEN`, so the repository's Actions workflow permissions need read and write access. A public repository publishes a public package. A private repository publishes a private one. When the job finishes, the release notes include the pull command and the image digest.

The Helm chart expects the same image. Set `image.repository` and `image.tag` in [`helm/openrecognition/values.yaml`](../helm/openrecognition/values.yaml).

## Manual image builds

[`.github/workflows/build-image.yml`](../.github/workflows/build-image.yml) builds the same image when you start it from the Actions tab: **Build image → Run workflow**. Pick the branch to build. It publishes `dev` and `sha-<commit>`, and it leaves `latest` and version tags alone. An optional tag input adds one more name, such as `nightly`. Choose `linux/amd64` alone when you do not need the Pi image; that build is faster. The job still waits until `/health/live` answers before it pushes.
