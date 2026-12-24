"""Source contracts that do not require a Home Assistant install."""

import ast
from pathlib import Path

COMPONENT_ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "openrecognition"


def _parse(name: str) -> ast.AST:
    return ast.parse((COMPONENT_ROOT / name).read_text())


def test_config_flow_imports_person_mappings():
    tree = _parse("config_flow.py")
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "const" and node.level == 1:
            imported.update(alias.name for alias in node.names)
    assert "CONF_PERSON_MAPPINGS" in imported


def test_config_flow_reports_errors_on_base():
    source = (COMPONENT_ROOT / "config_flow.py").read_text()
    assert 'return "invalid_auth"' in source
    assert 'return "cannot_connect"' in source
    assert 'return "invalid_ssl"' in source
    assert 'errors["base"] = _connection_error_key(exc)' in source
    assert 'errors["invalid_auth"]' not in source
    assert 'errors["cannot_connect"]' not in source


def test_config_flow_supports_reauth_and_reconfigure():
    source = (COMPONENT_ROOT / "config_flow.py").read_text()
    assert "async_step_reauth" in source
    assert "async_step_reconfigure" in source
    init = (COMPONENT_ROOT / "__init__.py").read_text()
    assert "ConfigEntryAuthFailed" in init
    assert "webhook_register_failed" in init


def test_options_flow_does_not_construct_config_entry():
    tree = _parse("config_flow.py")
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "OpenRecognitionOptionsFlow":
            methods = [item.name for item in node.body if isinstance(item, ast.FunctionDef)]
            assert "__init__" not in methods
            return
    raise AssertionError("OpenRecognitionOptionsFlow missing")


def test_services_return_optional_responses_and_unload():
    source = (COMPONENT_ROOT / "__init__.py").read_text()
    assert "SupportsResponse.OPTIONAL" in source
    assert "hass.services.async_remove" in source
    assert "async_add_executor_job" in source


def test_wyoming_transcript_is_passed_to_the_next_conversation():
    source = (COMPONENT_ROOT / "wyoming_listen.py").read_text()
    assert "AsyncClient.read_event" in source
    assert "async_converse" in source
    assert "extra_system_prompt" in source
    assert "note_wyoming_event" in source
    init = (COMPONENT_ROOT / "__init__.py").read_text()
    assert "async_start_wyoming_speaker_bridge" in init
    assert "async_stop_wyoming_speaker_bridge" in init
    const = (COMPONENT_ROOT / "const.py").read_text()
    assert "conversation_agent" not in const
    assert '"stt"' not in const


def test_assist_listeners_are_unsubscribed():
    source = (COMPONENT_ROOT / "assist.py").read_text()
    assert "async_on_unload" in source
    assert "async_listen" in source
    assert "cancel_start" in source
