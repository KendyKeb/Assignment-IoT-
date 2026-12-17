"""Local MQTT Gateway: telemetry ingestion + SQLite + command/ACK orchestration.

Run from repository root: python -m Gateway.app.main
Supports optional CoreIOT bridge and door-triggered webcam inference.
"""
from __future__ import annotations

import argparse
import json
import logging
import queue
import sys
import time
from pathlib import Path
from typing import Any

from Gateway.app.mqtt.contracts import (
    ContractError,
    TOPIC_COMMAND_REQUEST,
    TOPIC_COMMAND_RESULT,
    TOPIC_AI_EVENT,
    make_command,
    topics_for,
    utc_now,
    validate_event,
    validate_state,
    validate_telemetry,
)
from Gateway.app.storage.database import Database
from Gateway.config.runtime import database_path, get_settings

logger = logging.getLogger("gateway")


def encode(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


class GatewayService:
    def __init__(self, settings: dict[str, Any], db: Database, mqtt_client=None):
        self.settings = settings
        self.db = db
        self.topic_map = topics_for(settings)
        self.incoming: queue.Queue = queue.Queue(maxsize=int(settings["gateway"]["queue_maxsize"]))
        if mqtt_client is not None:
            self.mqtt = mqtt_client
        else:
            # Import Paho only when starting a live MQTT connection. Unit tests,
            # --init-db and --check-config do not require Paho to be installed.
            from Gateway.app.mqtt.local_client import LocalMqttClient
            self.mqtt = LocalMqttClient(
                settings["mqtt"], self.incoming, list(self.topic_map.keys())
            )
        self.max_bytes = int(settings["gateway"]["max_payload_bytes"])
        self.ack_timeout = float(settings["gateway"]["ack_timeout_seconds"])
        self.ai_worker = None
        self.ai_results = None
        if settings.get("ai", {}).get("enabled", False):
            from Gateway.app.ai.worker import AiWorker
            self.ai_results = queue.Queue(maxsize=int(settings["ai"]["result_queue_maxsize"]))
            self.ai_worker = AiWorker(db, settings["ai"], self.ai_results)
        self.cloud_bridge = None
        if settings.get("coreiot", {}).get("enabled", False):
            from Gateway.app.coreiot.bridge import CoreIotBridge
            self.cloud_bridge = CoreIotBridge(self, settings, db)

    def _publish_result(self, request_id: str, device_id: str, status: str, detail: str | None = None) -> None:
        result = {
            "schema_version": 1,
            "request_id": request_id,
            "device_id": device_id,
            "status": status,
            "timestamp": utc_now(),
        }
        if detail:
            result["detail"] = detail
        if not self.mqtt.publish(TOPIC_COMMAND_RESULT, encode(result), qos=1):
            logger.warning("Cannot publish command result %s (%s)", request_id, status)
        if self.cloud_bridge is not None:
            self.cloud_bridge.on_local_result(request_id, status, detail)

    def _command_request(self, raw: dict[str, Any], retained: bool) -> None:
        request_id = raw.get("request_id") if isinstance(raw, dict) else None
        requested_device = raw.get("device") if isinstance(raw, dict) else None
        try:
            if retained:
                raise ContractError("retained command requests are rejected")
            device, payload = make_command(raw, self.settings)
        except ContractError as exc:
            logger.warning("Rejected command request: %s", exc)
            if isinstance(request_id, str) and request_id and len(request_id) <= 128:
                self._publish_result(request_id, str(requested_device or "unknown"), "rejected", str(exc))
            return

        if not self.db.save_command(payload, self.ack_timeout):
            logger.warning("Duplicate request_id ignored: %s", payload["request_id"])
            self._publish_result(payload["request_id"], payload["device_id"], "duplicate_request_id")
            return

        topic = f"home/{device}/cmd"
        if not self.mqtt.publish(topic, encode(payload), qos=1):
            self.db.mark_command(payload["request_id"], "offline")
            self._publish_result(payload["request_id"], payload["device_id"], "offline", "MQTT broker unavailable")
            return

        # 'sent' means accepted into Paho's outgoing queue, NOT a node ACK.
        self.db.mark_command(payload["request_id"], "sent")
        self._publish_result(payload["request_id"], payload["device_id"], "sent")
        logger.info("Command dispatched request_id=%s topic=%s", payload["request_id"], topic)

    def _state(self, topic: str, payload: Any, device_id: str) -> None:
        validated = validate_state(payload, device_id)
        self.db.save_state(device_id, topic, validated)
        request_id = validated.get("request_id")
        if not request_id:
            return

        status = self.db.acknowledge(request_id, device_id, validated)
        if status:
            self._publish_result(request_id, device_id, status)
            logger.info("Node ACK request_id=%s status=%s", request_id, status)
        else:
            logger.warning("Unknown, duplicate, or ineligible ACK request_id=%s", request_id)

    def handle(self, topic: str, raw: bytes, retained: bool = False) -> None:
        route = self.topic_map.get(topic)
        if route is None:
            return
        if len(raw) > self.max_bytes:
            logger.warning("Oversize payload rejected (%s bytes) on %s", len(raw), topic)
            return
        try:
            message = json.loads(raw.decode("utf-8"))
            kind, device_id = route
            if kind == "telemetry":
                parsed = validate_telemetry(topic, message, device_id)
                inserted = self.db.save_telemetry(device_id, topic, parsed)
                logger.info("Telemetry: %s %s", topic, "saved" if inserted else "duplicate skipped")
            elif kind == "state":
                self._state(topic, message, device_id)
            elif kind in {"event", "ai_event"}:
                parsed = validate_event(message, device_id, ai=(kind == "ai_event"))
                if kind == "event" and retained and parsed.get("event") == "door_triggered":
                    logger.warning("Retained door trigger rejected on %s", topic)
                    return
                inserted = self.db.save_event(topic, parsed.get("device_id", device_id), parsed)
                logger.info("Event: %s %s", topic, "saved" if inserted else "duplicate skipped")
            elif kind == "command_request":
                self._command_request(message, retained)
        except (json.JSONDecodeError, UnicodeDecodeError, ContractError, TypeError) as exc:
            logger.warning("Rejected message on %s: %s", topic, exc)
        except Exception:
            logger.exception("Unexpected failure when processing %s", topic)

    def _drain_ai_results(self) -> None:
        """Commit AI event and request LED on the Gateway service thread.

        Only this internal worker path can actuate the LED from AI output;
        generic MQTT home/ai/event messages are persisted but not trusted to actuate.
        """
        if self.ai_results is None:
            return
        import hashlib
        for _ in range(10):
            try:
                trigger_id, result = self.ai_results.get_nowait()
            except queue.Empty:
                break
            try:
                self.handle(TOPIC_AI_EVENT, encode(result).encode("utf-8"))
                if not self.db.event_exists(result["event_id"]):
                    raise RuntimeError("AI result failed to persist")
                from Gateway.app.ai.worker import led_color
                req_id = "ai-led-" + hashlib.sha256(trigger_id.encode("utf-8")).hexdigest()[:32]
                identity_status = result["identity_status"]
                color = led_color(identity_status)
                self._command_request({
                    "device": "door",
                    "request_id": req_id,
                    "timestamp": utc_now(),
                    "command": "set_led",
                    "color": color,
                }, retained=False)
                self.db.finish_ai_job(trigger_id, result["event_id"])
                logger.info("AI trigger=%s status=%s LED=%s", trigger_id, identity_status, color)
            except Exception:
                logger.exception("Cannot persist/route AI trigger %s", trigger_id)
                # Running jobs are reset when the next Gateway process starts.

    def run(self, stop_event=None) -> None:
        """Run event loop. Optional stop_event supports clean automated integration tests."""
        self.db.initialize()
        self.mqtt.start()
        if self.ai_worker is not None:
            self.ai_worker.start()
        if self.cloud_bridge is not None:
            self.cloud_bridge.start()
        try:
            while stop_event is None or not stop_event.is_set():
                try:
                    topic, payload, retained = self.incoming.get(timeout=0.3)
                except queue.Empty:
                    pass
                else:
                    self.handle(topic, payload, retained)
                self._drain_ai_results()
                for expired in self.db.expire_commands():
                    logger.warning("ACK timeout: %s", expired["request_id"])
                    self._publish_result(expired["request_id"], expired["device_id"], "timeout")
                if self.cloud_bridge is not None:
                    self.cloud_bridge.pump()
        except KeyboardInterrupt:
            logger.info("Stopping Gateway")
        finally:
            if self.ai_worker is not None:
                self.ai_worker.stop()
            if self.cloud_bridge is not None:
                self.cloud_bridge.stop()
            self.mqtt.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description="BTL IoT Local MQTT Gateway")
    parser.add_argument("--check-config", action="store_true", help="validate settings without showing secrets")
    parser.add_argument("--init-db", action="store_true", help="create SQLite schema and exit")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    args = parser.parse_args()
    logging.basicConfig(level=args.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    try:
        settings = get_settings(require_password=not (args.init_db or args.check_config))
        path = database_path(settings)
        if args.check_config:
            print(f"Config OK: MQTT {settings['mqtt']['host']}:{settings['mqtt']['port']} [password hidden]")
            print(f"Devices: ENV={settings['devices']['env']} DOOR={settings['devices']['door']}")
            print(f"SQLite: {path}")
            cloud = settings["coreiot"]
            print(f"CoreIOT: {'ENABLED' if cloud['enabled'] else 'DISABLED'} "
                  f"{cloud['host']}:{cloud['port']} Gateway={cloud['gateway_name']} [token hidden]")
            ai = settings.get("ai", {})
            print(f"AI: {'ENABLED' if ai.get('enabled') else 'DISABLED'} camera={ai.get('camera_index', 0)}")
            return 0
        db = Database(path)
        if args.init_db:
            db.initialize()
            print(f"SQLite initialized: {path}")
            return 0
        GatewayService(settings, db).run()
        return 0
    except (ValueError, FileNotFoundError, json.JSONDecodeError) as exc:
        logger.error("Configuration error: %s", exc)
        return 2


if __name__ == "__main__":
    sys.exit(main())
