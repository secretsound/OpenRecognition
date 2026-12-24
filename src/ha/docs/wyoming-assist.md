# Wyoming Assist STT (core service)

Speaker identification **before** upstream STT is built into the main OpenRecognition server, not this HA repo.

## Enable

1. Open **Integrations → Wyoming (Assist)** in the OpenRecognition web UI, or `PATCH /v1/integrations/wyoming` (Wyoming is included in the default `pip install`)
3. Set **Upstream STT URI** to your real STT (e.g. `tcp://127.0.0.1:10300` for wyoming-faster-whisper)
4. Enable the integration (listens on `OPENRECOGNITION_WYOMING_URI`, default `tcp://0.0.0.0:10301`)

See also [docs/integrations/home-assistant.md](../../../docs/integrations/home-assistant.md) in the main project.

## Home Assistant pipeline

1. Enable Wyoming on OpenRecognition (Integrations → Wyoming). It listens on `OPENRECOGNITION_WYOMING_URI` (default port **10301**) and forwards to upstream speech-to-text such as Faster Whisper.
2. In HA: **Add integration → Wyoming Protocol** — choose the discovered **openrecognition** service (or add it manually with that host and port).
3. **Settings → Voice assistants →** set **Speech-to-text** to that OpenRecognition Wyoming service. Leave the conversation agent as the one you already use.
4. Leave **Put speaker details in the transcript** off unless the conversation agent can see nothing except the transcript text. Local Assist automations need the spoken words alone. The Home Assistant component can pass the speaker to the LLM through `extra_system_prompt`.
5. Enroll voices in OpenRecognition before expecting matches.

## HA custom component

Use [the custom component](../custom_components/openrecognition/) for:

- `sensor.openrecognition_last_speaker` / last match (webhooks and services)
- Presence and enrollment quality sensors
- `openrecognition.recognize_image` and related services

The last-speaker sensor is for automations. With the custom component installed, the conversation agent learns who spoke from `extra_system_prompt`. Turn on **Put speaker details in the transcript** only when that component is not installed and the agent needs the speaker in the text.

## Settings (environment)

| Variable | Default | Description |
|----------|---------|-------------|
| `OPENRECOGNITION_WYOMING_ENABLED` | `false` | Start Wyoming listener with the API |
| `OPENRECOGNITION_WYOMING_URI` | `tcp://0.0.0.0:10301` | Listen address (HA connects here) |
| `OPENRECOGNITION_WYOMING_UPSTREAM_URI` | `tcp://127.0.0.1:10300` | Real Wyoming STT (faster-whisper) |
| `OPENRECOGNITION_WYOMING_MIN_CONFIDENCE` | `0.75` | Speaker match threshold |
| `OPENRECOGNITION_WYOMING_ZEROCONF_ENABLED` | `true` | Advertise `_wyoming._tcp.local.` for HA discovery |
| `OPENRECOGNITION_WYOMING_ZEROCONF_NAME` | `openrecognition` | mDNS service name |

With **Put speaker details in the transcript** on, the spoken words stay first and a `Speaker: Luke (92%)` note follows. The same packet also carries `context.speaker` (`name`, `id`, `confidence`, and `person_entity_id` when the enrollment has `external_ids.homeassistant`). Home Assistant's Wyoming speech-to-text uses the text. The recognition webhook still updates **Last speaker** for automations.
