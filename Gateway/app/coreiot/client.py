"""Independent CoreIOT MQTT 3.1.1 transport (Paho 2.x).

MQTT network callbacks only enqueue RPC; business logic runs in GatewayService.
A successful QoS-1 PUBACK is transport acceptance, not proof that CoreIOT
has persisted the telemetry or executed a downstream command.
"""
from __future__ import annotations

import logging
import queue
import threading
from typing import Any

logger = logging.getLogger(__name__)

TOPIC_RPC = "v1/gateway/rpc"
TOPIC_CONNECT = "v1/gateway/connect"
TOPIC_TELEMETRY = "v1/gateway/telemetry"


class CoreIotMqttClient:
    def __init__(self, config: dict[str, Any], incoming: queue.Queue):
        import paho.mqtt.client as mqtt
        self._mqtt = mqtt
        self._queue = incoming
        self._connected = threading.Event()
        self._ready = threading.Event()
        self._generation = 0
        self._host = config["host"]
        self._port = config["port"]
        self._keepalive = config.get("keepalive", 60)
        self._ack_timeout = float(config.get("publish_timeout_seconds", 5))
        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=config.get("client_id", "btl-gateway-coreiot-v1"),
            protocol=mqtt.MQTTv311,
            reconnect_on_failure=True,
        )
        self._client.username_pw_set(config["access_token"], password=None)
        self._client.reconnect_delay_set(min_delay=1, max_delay=30)
        self._client.on_connect = self._on_connect
        self._client.on_subscribe = self._on_subscribe
        self._client.on_disconnect = self._on_disconnect
        self._client.on_connect_fail = self._on_connect_fail
        self._client.on_message = self._on_message

    @property
    def ready(self) -> bool:
        return self._connected.is_set() and self._ready.is_set()

    @property
    def generation(self) -> int:
        return self._generation

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code != 0:
            self._connected.clear()
            self._ready.clear()
            logger.error("CoreIOT refused MQTT connection: %s", reason_code)
            return
        self._connected.set()
        self._ready.clear()
        self._generation += 1
        result, _mid = client.subscribe(TOPIC_RPC, qos=1)
        if result != self._mqtt.MQTT_ERR_SUCCESS:
            logger.error("Cannot subscribe to CoreIOT RPC: %s", result)
        else:
            logger.info("CoreIOT connected; subscribing RPC (session=%d)", self._generation)

    def _on_subscribe(self, client, userdata, mid, reason_code_list, properties):
        if reason_code_list and all(not code.is_failure for code in reason_code_list):
            self._ready.set()
            logger.info("CoreIOT RPC subscription active")
        else:
            self._ready.clear()
            logger.error("CoreIOT RPC subscription rejected: %s", reason_code_list)

    def _on_disconnect(self, client, userdata, disconnect_flags, reason_code, properties):
        self._connected.clear()
        self._ready.clear()
        logger.warning("CoreIOT MQTT disconnected: %s", reason_code)

    def _on_connect_fail(self, client, userdata):
        logger.warning("CoreIOT unreachable; reconnect scheduled")

    def _on_message(self, client, userdata, msg):
        if msg.topic != TOPIC_RPC or msg.retain:
            return  # Retained RPC must never actuate a node.
        try:
            self._queue.put_nowait(bytes(msg.payload))
        except queue.Full:
            logger.error("CoreIOT RPC queue full; message dropped")

    def start(self) -> None:
        self._client.connect_async(self._host, self._port, self._keepalive)
        self._client.loop_start()
        logger.info("Starting CoreIOT MQTT transport %s:%d", self._host, self._port)

    def publish_confirmed(self, topic: str, payload: str) -> bool:
        """Block calling service thread until PUBACK or timeout, never MQTT callback thread."""
        if not self.ready:
            return False
        try:
            info = self._client.publish(topic, payload=payload, qos=1, retain=False)
            if info.rc != self._mqtt.MQTT_ERR_SUCCESS:
                return False
            info.wait_for_publish(timeout=self._ack_timeout)
            return bool(info.is_published())
        except (RuntimeError, ValueError, OSError) as exc:
            logger.warning("CoreIOT publish failed topic=%s: %s", topic, exc)
            return False

    def stop(self) -> None:
        self._client.disconnect()
        self._client.loop_stop()
