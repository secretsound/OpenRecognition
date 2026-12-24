"""Constants for the OpenRecognition Home Assistant integration."""

DOMAIN = "openrecognition"
MANUFACTURER = "OpenRecognition"

CONF_URL = "url"
CONF_API_KEY = "api_key"
CONF_VERIFY_SSL = "verify_ssl"
CONF_TIMEOUT = "timeout"
CONF_MIN_CONFIDENCE = "min_confidence"
CONF_POLL_INTERVAL = "poll_interval"
CONF_PERSON_MAPPINGS = "person_mappings"
CONF_REGISTER_WEBHOOK = "register_webhook"
CONF_WEBHOOK_DEBOUNCE = "webhook_debounce_seconds"
CONF_WEBHOOK_SUBSCRIPTION_ID = "webhook_subscription_id"
CONF_IDENTIFY_ON_UTTERANCE = "identify_on_every_utterance"

DEFAULT_TIMEOUT = 30.0
DEFAULT_POLL_INTERVAL = 60
DEFAULT_MIN_CONFIDENCE = 0.75
DEFAULT_WEBHOOK_DEBOUNCE = 30
DEFAULT_VERIFY_SSL = True

ATTR_ENROLLMENT_ID = "enrollment_id"
ATTR_LABEL = "label"
ATTR_CONFIDENCE = "confidence"
ATTR_MODALITY = "modality"
ATTR_RECOGNITION_TYPE = "recognition_type"
ATTR_PERSON_ENTITY_ID = "person_entity_id"
ATTR_EVENT = "event"
ATTR_GATE = "gate"
ATTR_REASON = "reason"
ATTR_ACCEPTED = "accepted"
ATTR_TRANSCRIPT = "transcript"
ATTR_REQUEST_ID = "request_id"
ATTR_SAMPLE_COUNT = "sample_count"
ATTR_VOICE_USABLE = "voice_usable"
ATTR_VOICE_SCORE = "voice_score"

EVENT_RECOGNITION_MATCH = "recognition.match"
EVENT_RECOGNITION_UNKNOWN = "recognition.unknown"
EVENT_RECOGNITION_NO_MATCH = "recognition.no_match"
EVENT_SPEAKER_IDENTIFIED = "openrecognition_speaker_identified"

SERVICE_RECOGNIZE_AUDIO = "recognize_audio"
SERVICE_RECOGNIZE_IMAGE = "recognize_image"
SERVICE_RECOGNIZE_VIDEO = "recognize_video"
SERVICE_AUDIO_GATE = "audio_gate"
SERVICE_RELOAD = "reload"
SERVICES = (
    SERVICE_RECOGNIZE_AUDIO,
    SERVICE_RECOGNIZE_IMAGE,
    SERVICE_RECOGNIZE_VIDEO,
    SERVICE_AUDIO_GATE,
    SERVICE_RELOAD,
)

PLATFORMS = ["sensor", "event"]
