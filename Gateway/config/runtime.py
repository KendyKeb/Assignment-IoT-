"""Load public + local JSON without importing or overwriting existing settings.py.

Run from any working directory. Secrets stay in config.local.json (gitignored).
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = Path(__file__).resolve().parent

DEFAULTS: dict[str, Any] = {
    "mqtt": {
        "host": "127.0.0.1",
        "port": 1883,
        "username": "iot_group",
        "client_id": "btl-gateway-local-v1",
        "keepalive": 60,
        "qos": 1,
    },
    "gateway": {
        "ack_timeout_seconds": 10,
        "request_max_age_seconds": 60,
        "max_payload_bytes": 8192,
        "queue_maxsize": 500,
        "device_online_timeout_seconds": 90,
    },
    "devices": {
        "env": "env-01",
        "door": "door-01",
    },
    "storage": {"database_path": "Gateway/data/gateway.sqlite3"},
    "ai": {
        "enabled": False,
        "camera_index": 0,
        "yolo_model": "Gateway/models/yolov8n.pt",
        "yunet_model": "Gateway/models/face_detection_yunet_2023mar.onnx",
        "sface_model": "Gateway/models/face_recognition_sface_2021dec.onnx",
        "gallery_path": "Gateway/data/face_data/embeddings.json",
        "person_confidence": 0.50,
        "face_threshold": 0.45,
        "sample_frames": 3,
        "min_known_frames": 2,
        "frame_spacing_seconds": 0.15,
        "result_queue_maxsize": 50,
        "max_trigger_age_seconds": 30
    },
    "coreiot": {
        "enabled": False,
        "host": "app.coreiot.io",
        "port": 1883,
        "tls": False,
        "protocol": "MQTTv311",
        "gateway_name": "Laptop_Gateway",
        "client_id": "btl-laptop-gateway-coreiot",
        "keepalive": 60,
        "publish_timeout_seconds": 5,
        "flush_interval_seconds": 1,
        "outbox_batch_size": 5,
        "rpc_queue_maxsize": 100,
        "devices": {"env-01": "YoloUNO_Env", "door-01": "YoloUNO_Door"},
    },
}


def _merge(dst: dict[str, Any], source: dict[str, Any]) -> None:
    for key, value in source.items():
        if isinstance(value, dict) and isinstance(dst.get(key), dict):
            _merge(dst[key], value)
        else:
            dst[key] = value


def _read_object(path: Path, required: bool) -> dict[str, Any]:
    if not path.is_file():
        if required:
            raise FileNotFoundError(f"Missing config file: {path}")
        return {}
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"Config must be a JSON object: {path}")
    return value


def get_settings(require_password: bool = True) -> dict[str, Any]:
    settings = copy.deepcopy(DEFAULTS)
    _merge(settings, _read_object(CONFIG_DIR / "config.json", required=True))
    _merge(settings, _read_object(CONFIG_DIR / "config.local.json", required=False))

    # Earlier project config used devices: {"env": "env-01", "door": "door-01"}.
    # Also support {"env": {"device_id": "env-01"}, ...}.
    devices = settings["devices"]
    for key in ("env", "door"):
        raw = devices.get(key)
        if isinstance(raw, str) and raw.strip():
            devices[key] = raw.strip()
        elif isinstance(raw, dict) and isinstance(raw.get("device_id"), str):
            devices[key] = raw["device_id"].strip()
        else:
            raise ValueError(f"devices.{key} must contain a device ID")
    if devices["env"] == devices["door"]:
        raise ValueError("ENV and DOOR must have distinct device IDs")

    mqtt = settings["mqtt"]
    if not isinstance(mqtt.get("host"), str) or not mqtt["host"].strip():
        raise ValueError("mqtt.host is required")
    port = mqtt.get("port")
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("mqtt.port must be an integer 1..65535")
    if not isinstance(mqtt.get("username"), str) or not mqtt["username"]:
        raise ValueError("mqtt.username is required")
    if require_password and not isinstance(mqtt.get("password"), str):
        raise ValueError("mqtt.password is missing: add it to config.local.json")

    for key in ("ack_timeout_seconds", "request_max_age_seconds", "max_payload_bytes", "queue_maxsize"):
        val = settings["gateway"][key]
        if type(val) not in (int, float) or val <= 0:
            raise ValueError(f"gateway.{key} must be positive")
    ai = settings["ai"]
    if type(ai.get("enabled")) is not bool:
        raise ValueError("ai.enabled must be boolean")
    if ai["enabled"]:
        if type(ai.get("camera_index")) is not int or ai["camera_index"] < 0:
            raise ValueError("ai.camera_index must be a nonnegative integer")
        for key in ("yolo_model", "yunet_model", "sface_model", "gallery_path"):
            raw = ai.get(key)
            if not isinstance(raw, str) or not raw.strip():
                raise ValueError(f"ai.{key} must be a path")
            path = Path(raw)
            ai[key] = str(path if path.is_absolute() else ROOT / path)
        for key in ("person_confidence", "face_threshold"):
            val = ai.get(key)
            if type(val) not in (int, float) or not 0 < val <= 1:
                raise ValueError(f"ai.{key} must be within (0,1]")
        for key in ("sample_frames", "min_known_frames", "result_queue_maxsize"):
            val = ai.get(key)
            if type(val) is not int or not 1 <= val <= 100:
                raise ValueError(f"ai.{key} must be integer 1..100")
        if ai["min_known_frames"] > ai["sample_frames"]:
            raise ValueError("ai.min_known_frames cannot exceed ai.sample_frames")
        age = ai.get("max_trigger_age_seconds")
        if type(age) not in (int, float) or not 1 <= age <= 3600:
            raise ValueError("ai.max_trigger_age_seconds must be within 1..3600")
        spacing = ai.get("frame_spacing_seconds")
        if type(spacing) not in (int, float) or not 0 <= spacing <= 10:
            raise ValueError("ai.frame_spacing_seconds must be within 0..10")
    cloud = settings["coreiot"]
    if type(cloud.get("enabled")) is not bool:
        raise ValueError("coreiot.enabled must be boolean")
    if cloud["enabled"]:
        if not isinstance(cloud.get("host"), str) or not cloud["host"].strip():
            raise ValueError("coreiot.host must be nonempty")
        if type(cloud.get("port")) is not int or not 1 <= cloud["port"] <= 65535:
            raise ValueError("coreiot.port must be integer 1..65535")
        if cloud.get("tls") is not False or cloud.get("protocol") != "MQTTv311":
            raise ValueError("This bridge supports MQTTv311 without TLS only; use enabled=false otherwise")
        token = cloud.get("access_token")
        if not isinstance(token, str) or not token.strip() or token == "YOUR_REAL_GATEWAY_TOKEN":
            raise ValueError("coreiot.access_token missing in config.local.json")
        names = cloud.get("devices")
        if not isinstance(names, dict):
            raise ValueError("coreiot.devices must be object")
        mapping = []
        for device_id in (devices["env"], devices["door"]):
            name = names.get(device_id)
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"coreiot.devices[{device_id!r}] missing")
            mapping.append(name)
        if mapping[0] == mapping[1]:
            raise ValueError("CoreIOT node names must be distinct")
        for key in ("outbox_batch_size", "rpc_queue_maxsize"):
            val = cloud.get(key)
            if type(val) is not int or val < 1 or val > 10000:
                raise ValueError(f"coreiot.{key} must be 1..10000")
        for key in ("publish_timeout_seconds", "flush_interval_seconds"):
            val = cloud.get(key)
            if type(val) not in (int, float) or val <= 0:
                raise ValueError(f"coreiot.{key} must be positive")
    return settings


def database_path(settings: dict[str, Any]) -> Path:
    raw = Path(settings["storage"]["database_path"])
    return raw if raw.is_absolute() else ROOT / raw
