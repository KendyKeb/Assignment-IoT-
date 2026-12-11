"""Paho MQTT v2 adapter. All heavy processing happens outside callback thread."""
from __future__ import annotations

import logging
import queue
import threading
from typing import Any

import paho.mqtt.client as mqtt

logger = logging.getLogger(__name__)


class LocalMqttClient:
    def __init__(self, mqtt_cfg: dict[str, Any], incoming: queue.Queue, subscriptions: list[str]):
        self._incoming = incoming
        self._subscriptions = subscriptions
        self._connected = threading.Event()
        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=mqtt_cfg.get("client_id", "btl-gateway-local-v1"),
            protocol=mqtt.MQTTv311,
            reconnect_on_failure=True,
        )
        self._client.username_pw_set(mqtt_cfg["username"], mqtt_cfg["password"])
        self._client.reconnect_delay_set(min_delay=1, max_delay=15)
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_connect_fail = self._on_connect_fail
        self._client.on_message = self._on_message
        self._host = mqtt_cfg["host"]
        self._port = mqtt_cfg["port"]
        self._keepalive = mqtt_cfg.get("keepalive", 60)
        self._qos = mqtt_cfg.get("qos", 1)

    @property
    def connected(self) -> bool:
        return self._connected.is_set()

    def _on_connect(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code != 0:
            self._connected.clear()
            logger.error("Local MQTT authentication/connection rejected: %s", reason_code)
            return
        self._connected.set()
        topics = [(topic, self._qos) for topic in self._subscriptions]
        result, _mid = client.subscribe(topics)
        if result != mqtt.MQTT_ERR_SUCCESS:
            logger.error("Cannot subscribe local MQTT topics (rc=%s)", result)
        else:
            logger.info("Connected to Mosquitto; subscriptions=%s", self._subscriptions)

    def _on_disconnect(self, client, userdata, disconnect_flags, reason_code, properties) -> None:
        self._connected.clear()
        logger.warning("Local MQTT disconnected: %s", reason_code)

    def _on_connect_fail(self, client, userdata) -> None:
        logger.warning("Cannot reach Mosquitto; auto-retry is active")

    def _on_message(self, client, userdata, msg) -> None:
        # Keep callbacks fast and thread-safe; bounded queue protects memory.
        try:
            self._incoming.put_nowait((msg.topic, bytes(msg.payload), bool(msg.retain)))
        except queue.Full:
            logger.error("Input queue is FULL: dropping MQTT message from %s", msg.topic)

    def start(self) -> None:
        # connect_async + loop_start retries even if Mosquitto is initially offline.
        self._client.connect_async(self._host, self._port, self._keepalive)
        self._client.loop_start()
        logger.info("Starting local MQTT client for %s:%s", self._host, self._port)

    def publish(self, topic: str, payload: str, qos: int = 1) -> bool:
        if not self.connected:
            return False
        info = self._client.publish(topic, payload=payload, qos=qos, retain=False)
        return info.rc == mqtt.MQTT_ERR_SUCCESS

    def stop(self) -> None:
        self._client.disconnect()
        self._client.loop_stop()
