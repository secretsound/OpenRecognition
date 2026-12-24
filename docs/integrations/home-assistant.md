# Home Assistant

Wyoming speaker ID is built into the OpenRecognition service. The custom component in [`src/ha`](../../src/ha/README.md) adds sensors, events, and recognize services so automations can react to a match.

## Custom component

1. Copy `src/ha/custom_components/openrecognition` into Home Assistant `custom_components`.
2. Restart Home Assistant and add the OpenRecognition integration.
3. Enter the service URL and an API key with `read` and `recognize` scopes. Use `admin` if the component should register its webhook.
4. Map each enrolled label to a `person` entity.

The component polls presence and also accepts webhooks, so last-speaker sensors update when a match lands. Services cover audio, image, video, and the speech gate. Automation examples are in [`src/ha/docs/automations.md`](../../src/ha/docs/automations.md).

## Wyoming Assist STT (built-in, optional)

Enable under **Integrations → Wyoming (Assist)** in the web UI or `PATCH /v1/integrations/wyoming`.

OpenRecognition listens as a Wyoming speech-to-text service: it receives pipeline PCM, runs gate + speaker ID **in-process**, then forwards audio to your upstream STT (e.g. wyoming-faster-whisper).

Wyoming + mDNS (`wyoming`, `zeroconf`) are included in the default install. Enable in the UI or set `OPENRECOGNITION_WYOMING_ENABLED=true`.

Use **two ports**:

| Service | Typical port | Who connects |
|---------|--------------|--------------|
| **faster-whisper** (upstream STT) | `10300` | OpenRecognition only |
| **OpenRecognition** (speaker proxy) | `10301` | Home Assistant Assist |

Point Home Assistant **Speech-to-text** at OpenRecognition (`tcp://host:10301`), not directly at Whisper.
Set **Upstream STT URI** to faster-whisper (`tcp://host:10300`).
Leave **Put speaker details in the transcript** off for local Assist automations. The Home Assistant component can pass the speaker to an LLM through `extra_system_prompt`. Turn the transcript option on only when the conversation agent can see nothing except the transcript text. In that case the spoken words stay first, and a `Speaker: Luke (92%)` note follows.

Do not use the same port for both — if Listen URI and Upstream STT share a port, OpenRecognition
cannot start and mDNS will not advertise a separate service for HA.

With **mDNS discovery** enabled (default), HA finds the service automatically:

1. **Settings → Devices & services → Add integration → Wyoming Protocol**
2. Pick the discovered **openrecognition** entry (or your configured discovery name)
3. Set **Speech-to-text** in your voice assistant to that Wyoming STT

Discovery advertises `_wyoming._tcp.local.` (same as Faster Whisper and Piper). This works when
OpenRecognition runs directly on the host network.

### Docker / dev container

If OpenRecognition runs in Docker (including Cursor dev containers), **mDNS often does not reach
Home Assistant** on your LAN — the container is on a bridge network (`172.x.x.x`), and multicast
is not forwarded to `192.168.x.x`.

**What works:**

1. Publish the Wyoming listen port on the **host**, e.g. `10301:10301` in `docker-compose.yml`.
   `EXPOSE 10301` in the Dockerfile only documents the port — it does not open it on your LAN.
2. In HA: **Add integration → Wyoming Protocol → Configure manually**  
   Host: your **machine's LAN IP** (not `172.x`, not `localhost` from another device)  
   Port: `10301` (or whatever **Listen URI** uses)
3. Optional: set **mDNS advertise host** in the UI to that same LAN IP (helps some setups; manual HA entry is still the reliable path).

For automatic mDNS from HA's subnet, run with `network_mode: host` (Linux only) or install OpenRecognition on the host OS instead of inside the container.

In the OpenRecognition web UI (**Integrations → Wyoming**), use **Scan network** to list discovered
Wyoming STT services and Home Assistant instances, or enter URIs manually.

## Enrollments and Home Assistant people

An enrollment can name a Home Assistant person by setting `external_ids.homeassistant` to the `person.*` entity id via `PATCH /v1/enrollments/{id}`.

## REST / YAML

Use a `rest_command` or call the API from AppDaemon / Node-RED.

### Audio gate (Assist pipeline)

```yaml
rest_command:
  openrecognition_gate:
    url: http://127.0.0.1:8080/v1/audio/gate
    method: POST
    headers:
      Authorization: !secret openrecognition_key
    content_type: multipart/form-data
```

Stop the pipeline when `gate` is `reject`.

### Speaker identify

`POST /v1/recognize/audio?mode=identify` with the same audio clip.

Map `entities[].label` to `person` entities.

### Webhooks

Subscribe via `POST /v1/integrations/webhooks` and trigger automations from HA webhook endpoints.
Configure MQTT via `GET/PATCH /v1/integrations/mqtt`.
