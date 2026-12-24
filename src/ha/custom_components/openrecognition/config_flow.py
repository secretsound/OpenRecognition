"""Config flow for OpenRecognition."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.selector import selector

from .api_client import (
    OpenRecognitionAuthError,
    OpenRecognitionClient,
    OpenRecognitionConnectionError,
    OpenRecognitionError,
    OpenRecognitionSslError,
)
from .const import (
    CONF_API_KEY,
    CONF_IDENTIFY_ON_UTTERANCE,
    CONF_MIN_CONFIDENCE,
    CONF_PERSON_MAPPINGS,
    CONF_POLL_INTERVAL,
    CONF_REGISTER_WEBHOOK,
    CONF_TIMEOUT,
    CONF_URL,
    CONF_VERIFY_SSL,
    CONF_WEBHOOK_DEBOUNCE,
    DEFAULT_MIN_CONFIDENCE,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_TIMEOUT,
    DEFAULT_VERIFY_SSL,
    DEFAULT_WEBHOOK_DEBOUNCE,
    DOMAIN,
)
from .mapping import mapping_fields, mappings_from_input, stored_person_mappings

_LOGGER = logging.getLogger(__name__)

STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_URL): str,
        vol.Required(CONF_API_KEY): str,
        vol.Optional(CONF_VERIFY_SSL, default=DEFAULT_VERIFY_SSL): bool,
        vol.Optional(CONF_REGISTER_WEBHOOK, default=True): bool,
    }
)


def _connection_error_key(exc: Exception) -> str:
    if isinstance(exc, OpenRecognitionAuthError):
        return "invalid_auth"
    if isinstance(exc, OpenRecognitionSslError):
        return "invalid_ssl"
    if isinstance(exc, OpenRecognitionConnectionError):
        return "cannot_connect"
    return "unknown"


async def _probe(url: str, api_key: str, verify_ssl: bool) -> dict[str, Any]:
    client = OpenRecognitionClient(
        url,
        api_key,
        verify_ssl=verify_ssl,
        timeout=DEFAULT_TIMEOUT,
    )
    return await client.get_capabilities()


def _options_schema(entry: config_entries.ConfigEntry, fields: list[tuple[str, str]]) -> vol.Schema:
    """Options form, including one person selector per enrolled label."""
    options = entry.options
    current = stored_person_mappings(options, entry.data)
    schema: dict[Any, Any] = {
        vol.Required(
            CONF_MIN_CONFIDENCE,
            default=options.get(CONF_MIN_CONFIDENCE, DEFAULT_MIN_CONFIDENCE),
        ): vol.All(vol.Coerce(float), vol.Range(min=0.0, max=1.0)),
        vol.Required(
            CONF_POLL_INTERVAL,
            default=options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL),
        ): vol.All(vol.Coerce(int), vol.Range(min=15, max=3600)),
        vol.Required(
            CONF_WEBHOOK_DEBOUNCE,
            default=options.get(CONF_WEBHOOK_DEBOUNCE, DEFAULT_WEBHOOK_DEBOUNCE),
        ): vol.All(vol.Coerce(int), vol.Range(min=0, max=86400)),
        vol.Required(
            CONF_IDENTIFY_ON_UTTERANCE,
            default=options.get(CONF_IDENTIFY_ON_UTTERANCE, False),
        ): bool,
    }
    for key, label in fields:
        description: dict[str, Any] = {"name": f"Person for {label}"}
        if current.get(label):
            description["suggested_value"] = current[label]
        schema[vol.Optional(key, description=description)] = selector(
            {"entity": {"domain": "person"}}
        )
    return vol.Schema(schema)


class OpenRecognitionConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._async_abort_entries_match({CONF_URL: user_input[CONF_URL]})
            try:
                caps = await _probe(
                    user_input[CONF_URL],
                    user_input[CONF_API_KEY],
                    user_input.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
                )
            except OpenRecognitionError as exc:
                errors["base"] = _connection_error_key(exc)
            else:
                if "speaker" not in str(caps.get("recognition_types", [])).lower():
                    _LOGGER.warning("OpenRecognition capabilities may not include speaker ID")
                return self.async_create_entry(
                    title=user_input[CONF_URL].rstrip("/"),
                    data={
                        CONF_URL: user_input[CONF_URL].rstrip("/"),
                        CONF_API_KEY: user_input[CONF_API_KEY],
                        CONF_VERIFY_SSL: user_input.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
                        CONF_REGISTER_WEBHOOK: user_input.get(CONF_REGISTER_WEBHOOK, True),
                        CONF_TIMEOUT: DEFAULT_TIMEOUT,
                        CONF_PERSON_MAPPINGS: {},
                    },
                    options={
                        CONF_MIN_CONFIDENCE: DEFAULT_MIN_CONFIDENCE,
                        CONF_POLL_INTERVAL: DEFAULT_POLL_INTERVAL,
                        CONF_WEBHOOK_DEBOUNCE: DEFAULT_WEBHOOK_DEBOUNCE,
                        CONF_IDENTIFY_ON_UTTERANCE: False,
                        CONF_PERSON_MAPPINGS: {},
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(STEP_USER_SCHEMA, user_input),
            errors=errors,
        )

    def _entry_from_context(self) -> config_entries.ConfigEntry:
        entry_id = self.context.get("entry_id")
        entry = self.hass.config_entries.async_get_entry(entry_id) if entry_id else None
        if entry is None:
            raise RuntimeError("OpenRecognition config entry is missing")
        return entry

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> FlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}
        entry = self._entry_from_context()
        if user_input is not None:
            try:
                await _probe(
                    entry.data[CONF_URL],
                    user_input[CONF_API_KEY],
                    entry.data.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
                )
            except OpenRecognitionError as exc:
                errors["base"] = _connection_error_key(exc)
            else:
                return self.async_update_reload_and_abort(
                    entry,
                    data={**entry.data, CONF_API_KEY: user_input[CONF_API_KEY]},
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): str}),
            errors=errors,
            description_placeholders={"url": entry.data.get(CONF_URL, "")},
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}
        entry = self._entry_from_context()
        if user_input is not None:
            try:
                await _probe(
                    user_input[CONF_URL],
                    user_input[CONF_API_KEY],
                    user_input.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
                )
            except OpenRecognitionError as exc:
                errors["base"] = _connection_error_key(exc)
            else:
                return self.async_update_reload_and_abort(
                    entry,
                    data={
                        **entry.data,
                        CONF_URL: user_input[CONF_URL].rstrip("/"),
                        CONF_API_KEY: user_input[CONF_API_KEY],
                        CONF_VERIFY_SSL: user_input.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
                        CONF_REGISTER_WEBHOOK: user_input.get(CONF_REGISTER_WEBHOOK, True),
                    },
                )
        suggested = {
            CONF_URL: entry.data.get(CONF_URL, ""),
            CONF_API_KEY: entry.data.get(CONF_API_KEY, ""),
            CONF_VERIFY_SSL: entry.data.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
            CONF_REGISTER_WEBHOOK: entry.data.get(CONF_REGISTER_WEBHOOK, True),
        }
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_SCHEMA, user_input or suggested
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        return OpenRecognitionOptionsFlow()


class OpenRecognitionOptionsFlow(config_entries.OptionsFlow):
    """Options flow. Home Assistant injects ``config_entry``; do not set it here."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        entry = self.config_entry
        errors: dict[str, str] = {}
        enrollments: list[dict[str, Any]] = []
        client = OpenRecognitionClient(
            entry.data[CONF_URL],
            entry.data[CONF_API_KEY],
            verify_ssl=entry.data.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
            timeout=entry.data.get(CONF_TIMEOUT, DEFAULT_TIMEOUT),
        )
        try:
            enrollments = await client.list_enrollments(etype="person")
        except OpenRecognitionError as exc:
            errors["base"] = _connection_error_key(exc)

        fields = mapping_fields(enrollments)
        if user_input is not None and not errors:
            return self.async_create_entry(
                title="",
                data={
                    CONF_MIN_CONFIDENCE: user_input[CONF_MIN_CONFIDENCE],
                    CONF_POLL_INTERVAL: user_input[CONF_POLL_INTERVAL],
                    CONF_WEBHOOK_DEBOUNCE: user_input.get(
                        CONF_WEBHOOK_DEBOUNCE, DEFAULT_WEBHOOK_DEBOUNCE
                    ),
                    CONF_IDENTIFY_ON_UTTERANCE: user_input.get(CONF_IDENTIFY_ON_UTTERANCE, False),
                    CONF_PERSON_MAPPINGS: mappings_from_input(user_input, fields),
                },
            )

        return self.async_show_form(
            step_id="init",
            data_schema=_options_schema(entry, fields),
            errors=errors,
        )
