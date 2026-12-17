"""CoreIOT Gateway MQTT bridge: announce devices, flush durable outbox, route RPC.

Runs synchronously in GatewayService's own thread. All public network access is
through CoreIotMqttClient; unit tests inject a fake transport.
"""
from __future__ import annotations

import json
import logging
import queue
import time
import uuid
from typing import Any

from Gateway.app.coreiot.client import TOPIC_CONNECT, TOPIC_RPC, TOPIC_TELEMETRY
from Gateway.app.coreiot.mappers import to_gateway_telemetry
from Gateway.app.mqtt.contracts import utc_now

logger = logging.getLogger(__name__)
FINAL = {"acked", "failed", "timeout", "offline", "publish_error", "rejected", "duplicate_request_id"}


class RpcValidationError(ValueError):
    pass


def translate_rpc(raw: bytes, cloud_names: dict[str, str]) -> tuple[str, Any, dict[str, Any]]:
    """Map ThingsBoard Gateway RPC to the local Gateway command-request contract."""
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise RpcValidationError("RPC must be valid UTF-8 JSON") from exc
    if not isinstance(doc, dict) or not isinstance(doc.get("data"), dict):
        raise RpcValidationError("RPC envelope must have data object")
    device = doc.get("device")
    data = doc["data"]
    rpc_id = data.get("id")
    if not isinstance(device, str) or not device.strip() or type(rpc_id) not in (int, str):
        raise RpcValidationError("RPC requires device and data.id")
    if type(rpc_id) is str and (not rpc_id or len(rpc_id) > 128):
        raise RpcValidationError("RPC data.id must be nonempty and short")
    if device not in cloud_names.values():
        raise RpcValidationError(f"unsupported CoreIOT device: {device}")
    if not isinstance(data.get("method"), str):
        raise RpcValidationError("RPC data.method is required")

    destination = "env" if device == cloud_names["env"] else "door"
    method, params = data["method"], data.get("params")
    if method == "set_led" and destination == "door":
        color = params.get("color") if isinstance(params, dict) else params
        if color not in ("green", "red", "neutral", "off"):
            raise RpcValidationError("set_led expects color green/red/neutral/off")
        command = {"command": "set_led", "color": color}
    elif method == "set_interval_ms" and destination == "env":
        interval = params.get("value") if isinstance(params, dict) else params
        if type(interval) is not int or not 500 <= interval <= 3600000:
            raise RpcValidationError("set_interval_ms expects integer 500..3600000")
        command = {"command": "set_interval_ms", "value": interval}
    else:
        raise RpcValidationError(f"unsupported RPC method/device: {method}/{device}")
    command.update({
        "device": destination,
        "request_id": "cloud-" + uuid.uuid4().hex,
        "timestamp": utc_now(),
    })
    return device, rpc_id, command


def rpc_reply(device: str, rpc_id: int | str, *, success: bool, status: str,
              request_id: str | None = None, error: str | None = None) -> str:
    result: dict[str, Any] = {"success": success, "status": status}
    if request_id:
        result["request_id"] = request_id
    if error:
        result["error"] = error[:256]
    return json.dumps({"device": device, "id": rpc_id, "data": result}, separators=(",", ":"))


class CoreIotBridge:
    def __init__(self, gateway, settings: dict[str, Any], db, client=None):
        self.gateway = gateway
        self.db = db
        self.cfg = settings["coreiot"]
        env_name = self.cfg["devices"][settings["devices"]["env"]]
        door_name = self.cfg["devices"][settings["devices"]["door"]]
        self.name_map = {
            settings["devices"]["env"]: env_name,
            settings["devices"]["door"]: door_name,
            "gateway-ai": door_name,
        }
        self.cloud_names = {"env": env_name, "door": door_name}
        self._rpc_queue: queue.Queue = queue.Queue(maxsize=int(self.cfg["rpc_queue_maxsize"]))
        if client is None:
            from Gateway.app.coreiot.client import CoreIotMqttClient
            client = CoreIotMqttClient(self.cfg, self._rpc_queue)
        self.client = client
        self._announced_generation = -1
        self._last_flush = 0.0
        self._retry_after = 0.0

    def start(self) -> None:
        self.client.start()

    def stop(self) -> None:
        self.client.stop()

    def _announce(self) -> bool:
        if not self.client.ready:
            return False
        if self._announced_generation == self.client.generation:
            return True
        for name in (self.name_map[self.gateway.settings["devices"]["env"]],
                     self.name_map[self.gateway.settings["devices"]["door"]]):
            body = json.dumps({"device": name}, separators=(",", ":"))
            if not self.client.publish_confirmed(TOPIC_CONNECT, body):
                logger.warning("Unable to announce CoreIOT device %s", name)
                return False
            logger.info("CoreIOT child announced: %s", name)
        self._announced_generation = self.client.generation
        return True

    def _invalid_rpc(self, raw: bytes, error: str) -> None:
        """Reply on correctly identified RPC even if method/device is invalid."""
        try:
            doc = json.loads(raw.decode("utf-8"))
            device, data = doc.get("device"), doc.get("data", {})
            rpc_id = data.get("id") if isinstance(data, dict) else None
            if not isinstance(device, str) or type(rpc_id) not in (str, int):
                return
            if type(rpc_id) is str and (not rpc_id or len(rpc_id) > 128):
                return
            request_id = "cloud-" + uuid.uuid4().hex
            if self.db.register_cloud_rpc(request_id, device, rpc_id):
                self.db.store_cloud_rpc_reply(request_id, rpc_reply(device, rpc_id,
                    success=False, status="rejected", error=error))
            else:
                self.db.requeue_cloud_rpc_reply(device, rpc_id)
        except (ValueError, AttributeError, TypeError):
            logger.warning("Malformed cloud RPC without reply routing: %s", error)

    def _handle_rpc(self, raw: bytes) -> None:
        try:
            device, rpc_id, command = translate_rpc(raw, self.cloud_names)
        except RpcValidationError as exc:
            logger.warning("Rejected CoreIOT RPC: %s", exc)
            self._invalid_rpc(raw, str(exc))
            return
        req_id = command["request_id"]
        if not self.db.register_cloud_rpc(req_id, device, rpc_id):
            logger.warning("Duplicate CoreIOT RPC %s/%s not re-executed", device, rpc_id)
            self.db.requeue_cloud_rpc_reply(device, rpc_id)
            return
        # Registers correlation before dispatch: immediate offline/rejected results are captured.
        self.gateway._command_request(command, retained=False)

    def on_local_result(self, request_id: str, status: str, detail: str | None = None) -> None:
        if status not in FINAL:
            return  # 'sent' is NOT an ESP32 application ACK.
        record = self.db.cloud_rpc_by_request(request_id)
        if record is None:
            return  # Locally initiated command, not a cloud RPC.
        success = status == "acked"
        reply = rpc_reply(record["device_name"], json.loads(record["rpc_id_json"]),
                          success=success, status=status, request_id=request_id, error=detail)
        self.db.store_cloud_rpc_reply(request_id, reply)

    def _flush_replies(self) -> bool:
        for row in self.db.pending_cloud_rpc_replies(limit=5):
            if not self.client.publish_confirmed(TOPIC_RPC, row["reply_json"]):
                return False
            self.db.mark_cloud_rpc_replied(row["request_id"])
        return True

    def _flush_outbox(self) -> bool:
        for row in self.db.pending_outbox(limit=int(self.cfg["outbox_batch_size"])):
            try:
                payload = to_gateway_telemetry(row, self.name_map)
                body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
            except (ValueError, TypeError, KeyError) as exc:
                # Quarantine bad rows so one corrupt event cannot block all future
                # telemetry; admins can inspect state=invalid in cloud_outbox.
                self.db.mark_outbox_invalid(row["id"], f"map_error: {exc}")
                logger.error("Outbox row %s quarantined: %s", row["id"], exc)
                continue
            if not self.client.publish_confirmed(TOPIC_TELEMETRY, body):
                self.db.mark_outbox_retry(row["id"], "MQTT PUBACK missing/disconnected")
                return False
            self.db.mark_outbox_sent(row["id"])
        return True

    def pump(self) -> None:
        if not self.client.ready or time.monotonic() < self._retry_after:
            return
        if not self._announce():
            self._retry_after = time.monotonic() + 3
            return
        for _ in range(10):
            try:
                data = self._rpc_queue.get_nowait()
            except queue.Empty:
                break
            self._handle_rpc(data)
        if time.monotonic() - self._last_flush < float(self.cfg["flush_interval_seconds"]):
            return
        self._last_flush = time.monotonic()
        if not self._flush_replies() or not self._flush_outbox():
            self._retry_after = time.monotonic() + 3
