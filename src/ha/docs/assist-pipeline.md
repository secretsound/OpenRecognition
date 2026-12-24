# Assist voice pipeline

OpenRecognition identifies **who is speaking** by gating non-speech audio, then matching speaker embeddings against enrolled voices.

## Latency strategy

| Step | Endpoint | When |
|------|----------|------|
| Gate | `POST /v1/audio/gate` | Always first on constrained hardware (Pi satellite) |
| Identify | `POST /v1/recognize/audio?mode=identify` | Only when gate returns `accept` and you need the speaker label |

See [onnx-roadmap.md](../../../docs/onnx-roadmap.md) for pack-specific guidance.

## Recommended: Wyoming speech-to-text

Enable **Integrations → Wyoming** on the OpenRecognition server. In Home Assistant, add the Wyoming integration and use it as **Speech-to-text**. Keep the conversation agent you already use.

Leave **Put speaker details in the transcript** off for local automations. The Home Assistant component can pass the speaker to an LLM without changing the spoken words. Turn the transcript option on only when the agent can see nothing except that text.

```text
Voice PE → HA Wyoming → OpenRecognition (gate + identify) → Faster Whisper
        → "turn on the kitchen lights" → your conversation agent
```

Full setup: [wyoming-assist.md](wyoming-assist.md).

## Custom component (bus events)

When **Identify on every Assist utterance** is enabled in HA integration options, the component listens for Assist pipeline events and, when raw audio is present, calls the REST API. This is a fallback — **Wyoming integration is preferred** because HA often does not expose STT audio on the event bus.

Updates when it works:

- `sensor.openrecognition_last_speaker`
- Event `openrecognition_speaker_identified`

## Fallback: `rest_command` + automation

See [docs/integrations/home-assistant.md](../../../docs/integrations/home-assistant.md) for `rest_command` examples when you cannot change the pipeline STT provider.

## Webhook path (push)

With **Register recognition webhook** enabled on the HA custom component, OpenRecognition POSTs match events for automations. This complements voice (camera, Frigate, etc.) without polling.

## Re-enrollment

After switching from heuristic to ONNX speaker models, re-enroll voices. See [docs/models.md](../../../docs/models.md).
