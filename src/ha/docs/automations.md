# Automation examples

Examples assume the [OpenRecognition custom component](../README.md) is configured with person mappings (`luke` → `person.luke`).

## Personalized music (last speaker)

```yaml
automation:
  - alias: Play Luke playlist when Luke speaks
    trigger:
      - platform: state
        entity_id: sensor.openrecognition_last_speaker
    condition:
      - condition: template
        value_template: "{{ trigger.to_state.state == 'luke' }}"
      - condition: template
        value_template: "{{ trigger.to_state.attributes.confidence | float(0) >= 0.8 }}"
    action:
      - service: media_player.play_media
        target:
          entity_id: media_player.kitchen
        data:
          media_content_id: spotify:playlist:YOUR_LUKE_PLAYLIST
          media_content_type: music
```

Alternative trigger on bus event:

```yaml
trigger:
  - platform: event
    event_type: openrecognition_speaker_identified
condition:
  - condition: template
    value_template: "{{ trigger.event.data.label == 'luke' }}"
```

## Deny actions for unknown speakers

```yaml
condition:
  - condition: template
    value_template: >
      {{ trigger.to_state.state not in ['unknown', 'unavailable', 'none']
         and trigger.to_state.attributes.confidence | float(0) >= 0.75 }}
```

## Multi-user household (`choose`)

```yaml
action:
  - choose:
      - conditions:
          - condition: template
            value_template: "{{ states('sensor.openrecognition_last_speaker') == 'luke' }}"
        sequence:
          - service: scene.turn_on
            target:
              entity_id: scene.luke_home
      - conditions:
          - condition: template
            value_template: "{{ states('sensor.openrecognition_last_speaker') == 'jane' }}"
        sequence:
          - service: scene.turn_on
            target:
              entity_id: scene.jane_home
```

## Who is in this photo?

```yaml
automation:
  - alias: Identify person on doorbell snapshot
    trigger:
      - platform: state
        entity_id: binary_sensor.doorbell_person
        to: "on"
    action:
      - service: camera.snapshot
        target:
          entity_id: camera.doorbell
        data:
          filename: /config/www/tmp/doorbell.jpg
      - service: openrecognition.recognize_image
        response_variable: recognized
        data:
          file_path: /config/www/tmp/doorbell.jpg
          camera_id: doorbell
          min_confidence: 0.7
      - service: notify.mobile_app_phone
        data:
          title: Who is at the door?
          message: >
            {% set match = recognized.entities[0] if recognized.entities else {} %}
            {{ match.label | default('unknown') }}
            ({{ match.confidence | float(0) | round(2) }})
```

`recognized.entities` is the API result from that call. The same response shape is returned by `openrecognition.recognize_audio`, `openrecognition.recognize_video`, and `openrecognition.audio_gate`.

Or use `image_url` with a Frigate / camera proxy URL:

```yaml
- service: openrecognition.recognize_image
  data:
    image_url: "{{ trigger.event.data.url }}"
    zone: front_door
```

## Voice enrollment quality guard

Only run speaker-sensitive automations when voice enrollment is usable:

```yaml
condition:
  - condition: template
    value_template: >
      {{ state_attr('sensor.openrecognition_voice_quality_luke', 'voice_usable') == true }}
```

## Recognition webhook (integration-registered)

```yaml
trigger:
  - platform: event
    event_type: recognition.match
action:
  - service: logbook.log
    data:
      name: OpenRecognition
      message: >
        {{ trigger.event.data.entities[0].label }}
        seen on {{ trigger.event.data.meta.camera_id }}
```
