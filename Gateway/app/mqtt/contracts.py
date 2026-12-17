"""Minimal MQTT v1 topic and payload contract for the local gateway.

Node_DOOR publishes the telemetry, state and door-event topics and subscribes to home/<device>/cmd; home/ai/event is produced inside the Gateway.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
from typing import Any

TOPIC_COMMAND_REQUEST = "home/gateway/command_request"
TOPIC_COMMAND_RESULT = "home/gateway/command_result"
TOPIC_AI_EVENT = "home/ai/event"
TOPIC_DOOR_EVENT = "home/door/event"
ALLOWED_IDENTITY_STATUS = {"known", "unverified", "no_person", "recognition_error"}


class ContractError(ValueError):
    pass


def topics_for(settings: dict[str, Any]) -> dict[str, tuple[str, str]]:
    """Map exact topics to (kind, expected_device_id)."""
    env = settings["devices"]["env"]
    door = settings["devices"]["door"]
    return {
        "home/env/telemetry": ("telemetry", env),
        "home/door/telemetry": ("telemetry", door),
        "home/env/state": ("state", env),
        "home/door/state": ("state", door),
        TOPIC_DOOR_EVENT: ("event", door),
        TOPIC_AI_EVENT: ("ai_event", "gateway-ai"),
        TOPIC_COMMAND_REQUEST: ("command_request", "gateway"),
    }


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _is_number(value: Any) -> bool:
    return type(value) in (int, float) and isfinite(value)


def _validate_timestamp(value: Any) -> None:
    if value is None:
        return
    if not isinstance(value, str) or not value.strip():
        raise ContractError("timestamp must be an ISO-8601 string")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError("timestamp must use ISO-8601") from exc
    if dt.tzinfo is None:
        raise ContractError("timestamp needs a UTC offset / Z")


def _base(payload: Any, expected_device_id: str, *, require_id: bool = True) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ContractError("message must be a JSON object")
    if require_id and payload.get("device_id") != expected_device_id:
        raise ContractError(f"device_id must be {expected_device_id!r}")
    if not require_id and payload.get("device_id", expected_device_id) != expected_device_id:
        raise ContractError(f"device_id does not match topic ({expected_device_id})")
    if "schema_version" in payload and (type(payload["schema_version"]) is not int or payload["schema_version"] != 1):
        raise ContractError("unsupported schema_version")
    if "seq" in payload and (type(payload["seq"]) is not int or payload["seq"] < 0):
        raise ContractError("seq must be a nonnegative integer")
    _validate_timestamp(payload.get("timestamp"))
    return payload


def validate_telemetry(topic: str, payload: Any, expected_id: str) -> dict[str, Any]:
    payload = _base(payload, expected_id)
    if topic == "home/env/telemetry":
        if not _is_number(payload.get("temperature")):
            raise ContractError("temperature must be finite number in deg C")
        if not _is_number(payload.get("humidity")) or not 0 <= payload["humidity"] <= 100:
            raise ContractError("humidity must be 0..100 percent")
    elif topic == "home/door/telemetry":
        if not _is_number(payload.get("distance_cm")) or payload["distance_cm"] < 0:
            raise ContractError("distance_cm must be a nonnegative finite number")
        if type(payload.get("near")) is not bool:
            raise ContractError("near must be boolean")
    else:
        raise ContractError(f"unknown telemetry topic: {topic}")
    return payload


def validate_state(payload: Any, expected_id: str) -> dict[str, Any]:
    payload = _base(payload, expected_id, require_id=False)
    request_id = payload.get("request_id")
    if request_id is not None and (not isinstance(request_id, str) or not 1 <= len(request_id) <= 128):
        raise ContractError("request_id must be nonempty string up to 128 chars")
    if request_id is not None and type(payload.get("applied")) is not bool:
        raise ContractError("state with request_id must include boolean applied")
    if request_id is not None and payload.get("device_id") != expected_id:
        raise ContractError("ACK state must explicitly include correct device_id")
    return payload


def validate_event(payload: Any, expected_id: str, ai: bool) -> dict[str, Any]:
    payload = _base(payload, expected_id, require_id=ai)
    if not isinstance(payload.get("event_id"), str) or not payload["event_id"]:
        raise ContractError("event_id is required to deduplicate events")
    if not isinstance(payload.get("event"), str) or not payload["event"]:
        raise ContractError("event name is required")
    if ai and payload.get("identity_status") not in ALLOWED_IDENTITY_STATUS:
        raise ContractError("AI identity_status must be one of known/unverified/no_person/recognition_error")
    return payload


def make_command(request: Any, settings: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    if not isinstance(request, dict):
        raise ContractError("command request must be a JSON object")
    device = request.get("device")
    if device in ("door", settings["devices"]["door"]):
        destination = "door"
    elif device in ("env", settings["devices"]["env"]):
        destination = "env"
    else:
        raise ContractError("device must be 'door' or 'env' (or matching device_id)")
    request_id = request.get("request_id")
    if not isinstance(request_id, str) or not 8 <= len(request_id) <= 128:
        raise ContractError("request_id must be an 8..128 character string")
    _validate_timestamp(request.get("timestamp"))
    if not isinstance(request.get("timestamp"), str):
        raise ContractError("request timestamp is required")
    try:
        sent_at = datetime.fromisoformat(request["timestamp"].replace("Z", "+00:00"))
        age = (datetime.now(timezone.utc) - sent_at).total_seconds()
        max_age = float(settings["gateway"]["request_max_age_seconds"])
        if age < -10 or age > max_age:
            raise ContractError("request timestamp is expired or in the future")
    except (OverflowError, ValueError) as exc:
        if isinstance(exc, ContractError):
            raise
        raise ContractError("invalid command timestamp") from exc

    command = request.get("command")
    payload: dict[str, Any] = {
        "schema_version": 1,
        "request_id": request_id,
        "device_id": settings["devices"][destination],
        "timestamp": utc_now(),
        "command": command,
    }
    if destination == "door" and command == "set_led":
        color = request.get("color")
        if color not in {"green", "red", "off", "neutral"}:
            raise ContractError("set_led.color must be green/red/off/neutral")
        payload["color"] = color
    elif destination == "env" and command == "set_interval_ms":
        value = request.get("value")
        if type(value) is not int or not 500 <= value <= 3600000:
            raise ContractError("set_interval_ms.value must be integer 500..3600000")
        payload["value"] = value
    else:
        raise ContractError("command not allowed for this device")
    return destination, payload
