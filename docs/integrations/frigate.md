# Frigate

When Frigate publishes an event, send the snapshot URL to OpenRecognition. The service fetches the image, matches it against the gallery, and can notify Home Assistant by webhook or MQTT.

Create an API key with the `recognize` scope. Frigate and OpenRecognition need to reach each other on the LAN. If OpenRecognition runs in Docker, use the host or container name Frigate can resolve, not `127.0.0.1` from another machine.

## Recognize a snapshot

```bash
curl -X POST http://openrecognition:8080/v1/recognize/image/url \
  -H "Authorization: Bearer $KEY" \
  -H "Content-Type: application/json" \
  -d '{"url": "http://frigate:5000/api/events/EVENT_ID/snapshot.jpg", "context": {"camera_id": "front_door"}}'
```

A match returns `entities[].label` and `entities[].confidence`. An unknown face or pet comes back with `unknown` when that option is on.

## Home Assistant automation

This example listens for a Frigate event, asks OpenRecognition who is in the snapshot, and writes the label to an `input_text` helper. Change the helper, camera, and URLs to match your setup.

```yaml
automation:
  - alias: Identify who Frigate saw
    trigger:
      - platform: mqtt
        topic: frigate/events
    condition:
      - condition: template
        value_template: "{{ trigger.payload_json['type'] == 'end' }}"
      - condition: template
        value_template: "{{ trigger.payload_json['after']['camera'] == 'front_door' }}"
    action:
      - variables:
          event_id: "{{ trigger.payload_json['after']['id'] }}"
      - service: rest_command.openrecognition_frigate_snapshot
        data:
          event_id: "{{ event_id }}"
        response_variable: recognized
      - service: input_text.set_value
        target:
          entity_id: input_text.front_door_last_person
        data:
          value: "{{ recognized.content.entities[0].label | default('unknown') }}"

rest_command:
  openrecognition_frigate_snapshot:
    url: http://openrecognition:8080/v1/recognize/image/url
    method: POST
    headers:
      Authorization: !secret openrecognition_key
      Content-Type: application/json
    payload: >
      {"url": "http://frigate:5000/api/events/{{ event_id }}/snapshot.jpg",
       "context": {"camera_id": "front_door", "trigger": "frigate"}}
```

If you installed the [Home Assistant component](../../src/ha/README.md), `openrecognition.recognize_image` can take the same snapshot URL. Map the returned label to a `person` entity in the integration options.

Webhook subscribers receive `recognition.match` and `recognition.unknown` with `camera_id` set when the request included it.
