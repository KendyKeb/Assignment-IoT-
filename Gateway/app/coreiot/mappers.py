"""Map stored local messages to the CoreIOT Gateway telemetry payload.

Requires a real tenant test before enabling any cloud publishing.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any


def to_gateway_telemetry(row: dict[str, Any], name_map: dict[str, str] | None = None) -> dict[str, list[dict[str, Any]]]:
    """Convert one durable outbox row into v1/gateway/telemetry format."""
    source = json.loads(row["payload_json"])
    if not isinstance(source, dict):
        raise ValueError("outbox payload must be a JSON object")
    source_kind = row["source_kind"]
    if source_kind == "telemetry":
        if row["local_topic"] == "home/env/telemetry":
            keys = ("temperature", "humidity")
        elif row["local_topic"] == "home/door/telemetry":
            keys = ("distance_cm", "near")
        else:
            raise ValueError("unknown telemetry topic")
        if not all(k in source for k in keys):
            raise ValueError("missing telemetry values")
        values = {k: source[k] for k in keys}
    elif source_kind == "event":
        # 'identity' is needed by the user's Has identity Rule Chain branch.
        # Do NOT map unverified to 'stranger': identity is not proof of intrusion.
        keys = ("event", "event_id", "identity", "identity_status", "person_count",
                "reason", "trigger_event_id", "distance_cm")
        values = {k: source[k] for k in keys if k in source}
        if "event" not in values or "event_id" not in values:
            raise ValueError("missing event fields")
    else:
        raise ValueError("unknown outbox source_kind")

    stamp = source.get("timestamp") or row["created_at"]
    dt = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timestamp must include timezone")
    ts = int(dt.astimezone(timezone.utc).timestamp() * 1000)
    # AI is executed on the laptop, but the project has only two CoreIOT child
    # devices. The event is attributed to the Door entity for the demo.
    # Retain exact source in telemetry so it is not mistaken for MCU inference.
    local_name = row["device_id"]
    cloud_name = name_map.get(local_name) if name_map else local_name
    if not cloud_name:
        raise ValueError(f"unmapped CoreIOT source device: {local_name}")
    if source_kind == "event":
        values["event_source"] = local_name
    return {cloud_name: [{"ts": ts, "values": values}]}
