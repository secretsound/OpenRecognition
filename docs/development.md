# Development

## Dev Container (recommended)

Dependencies (`uvicorn`, `fastapi`, `onnxruntime`, **Deno 2**, etc.) are **installed in the image at build time**. The repo is bind-mounted at `/workspace` when the container starts. On a new data directory the console asks you to create the admin account. Web UI dependencies are installed with the commands in [Web frontend](#web-frontend).

### Setup

1. Install Docker and the Dev Containers extension.
2. **Reopen in Container** (rebuild if you changed the Dockerfile).
3. Run the API:
   - Task: **OpenRecognition: serve (reload)**
   - Or: `openrecognition serve`
   - Or: F5 → **OpenRecognition API**

```bash
curl http://127.0.0.1:8080/health
```

**Python interpreter:** `/usr/local/bin/python` (set automatically in the dev container).

**API docs:** [Swagger](http://127.0.0.1:8080/docs) · [ReDoc](http://127.0.0.1:8080/redoc)

**Web UI:** [http://127.0.0.1:8080/](http://127.0.0.1:8080/) after `deno task build` in [`src/web/`](../src/web/). For hot reload, see [src/web/README.md](../src/web/README.md). UI conventions: [ui-design.md](ui-design.md).

Do **not** use a host `.venv` inside the repo — it is gitignored and will conflict if created on the host before opening the container.

### Optional MQTT

```bash
docker compose -f .devcontainer/docker-compose.yml --profile mqtt up -d mosquitto
```

## Local (without Dev Container)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
openrecognition bootstrap
openrecognition serve
```

Requires `libsndfile` on the host.

## Production-like Docker

```bash
docker compose up --build
```

Uses [docker/Dockerfile.edge](../docker/Dockerfile.edge). Bootstrap runs on container start via `docker/entrypoint.sh`. Gallery data is `/data` and model weights are `/models`; set `OPENRECOGNITION_DATA_PATH` or `OPENRECOGNITION_MODELS_PATH` to mount a NAS share on either one.

## Environment

| Variable | Dev Container default |
|----------|------------------------|
| `OPENRECOGNITION_DATA_DIR` | `/data` |
| `OPENRECOGNITION_MODELS_DIR` | `/workspace/models` |
| `OPENRECOGNITION_MODEL_PACKS_DIR` | `/workspace/model-packs` (older downloads are still found here) |
| `OPENRECOGNITION_HOST` | `0.0.0.0` |
| `OPENRECOGNITION_WEB_ORIGIN` | `https://localhost:5173` (Vite dev HTTPS + session cookies; required for mic) |

## Web frontend

```bash
cd src/web && deno task install
deno task build        # writes to src/web/dist/ (served by FastAPI at /); needs Node.js for vue-tsc
# or for development:
OPENRECOGNITION_WEB_ORIGIN=https://localhost:5173 openrecognition serve
deno task dev
```

## Troubleshooting

**New dependency in `pyproject.toml`**

```bash
pip install -e ".[dev]"
```

**Stale image after Dockerfile changes**

Dev Containers: **Rebuild Container**.
