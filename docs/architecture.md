# Architecture

OpenRecognition is a Python FastAPI service using ONNX Runtime (with heuristic fallbacks) and a SQLite embedding gallery.

## Modules

- `api/` — HTTP routes and auth dependencies
- `gallery/` — enrollments, embeddings, matching
- `inference/` — audio gate, speaker, vision engines
- `integrator/` — webhooks, debounce, MQTT, optional Wyoming (Assist STT proxy), MCP over stdio and HTTP
- `auth/` — API keys, web sessions, and OAuth sign-in for MCP clients

## Data flow

1. Media in → pipeline (detect → embed)
2. Compare to enrolled centroids in SQLite
3. Optional webhooks / MQTT / presence update

The web console at `/` is a Vue SPA. Daily work lives under **Use** (Overview, Library, Recognize, Activity). Configuration lives under **Set up** (Connections, Users, API keys, Models, Settings). Visible labels can differ from routes (`Library` is `/enrollments`, `Recognize` is `/test`).

`GET /v1/auth/me` returns the signed-in name, scopes, and console role (`admin`, `operator`, `viewer`). Enrollment list and detail include `quality` and `last_seen_at` so the library and profile About pane do not need extra round trips.

See the project plan for milestone details. ONNX model rollout: [onnx-roadmap.md](onnx-roadmap.md). Console conventions: [ui-design.md](ui-design.md).
