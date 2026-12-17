"""Send approved command THROUGH Gateway, await correlated Node ACK/status.

Examples:
  python -m Gateway.tools.send_command --device door --command set_led --color green
  python -m Gateway.tools.send_command --device env --command set_interval_ms --value 2000
"""
from __future__ import annotations

import argparse
import json
import threading
import uuid

import paho.mqtt.client as mqtt

from Gateway.app.mqtt.contracts import TOPIC_COMMAND_REQUEST, TOPIC_COMMAND_RESULT, utc_now
from Gateway.config.runtime import get_settings

FINAL = {"acked", "failed", "late_acked", "late_failed", "rejected", "offline", "publish_error", "timeout", "duplicate_request_id"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", choices=["door", "env"], required=True)
    parser.add_argument("--command", choices=["set_led", "set_interval_ms"], required=True)
    parser.add_argument("--color", choices=["green", "red", "off", "neutral"])
    parser.add_argument("--value", type=int)
    parser.add_argument("--wait", type=int, default=20, help="seconds to wait for final result")
    args = parser.parse_args()
    request = {
        "request_id": str(uuid.uuid4()),
        "timestamp": utc_now(),
        "device": args.device,
        "command": args.command,
    }
    if args.command == "set_led":
        if args.device != "door" or args.color is None:
            parser.error("set_led requires --device door --color ...")
        request["color"] = args.color
    else:
        if args.device != "env" or args.value is None:
            parser.error("set_interval_ms requires --device env --value ...")
        request["value"] = args.value

    cfg = get_settings()["mqtt"]
    connected = threading.Event()
    subscribed = threading.Event()
    completed = threading.Event()
    outcome = {"status": None}

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            connected.set()
            client.subscribe(TOPIC_COMMAND_RESULT, qos=1)
        else:
            print(f"MQTT connection rejected: {reason_code}")

    def on_subscribe(client, userdata, mid, reason_code_list, properties):
        if all(not rc.is_failure for rc in reason_code_list):
            subscribed.set()

    def on_message(client, userdata, msg):
        try:
            result = json.loads(msg.payload.decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError):
            return
        if result.get("request_id") != request["request_id"]:
            return
        print("RESULT:", json.dumps(result, ensure_ascii=False))
        if result.get("status") in FINAL:
            outcome["status"] = result["status"]
            completed.set()

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"gateway-cli-{uuid.uuid4().hex[:12]}")
    client.username_pw_set(cfg["username"], cfg["password"])
    client.on_connect = on_connect
    client.on_subscribe = on_subscribe
    client.on_message = on_message
    client.connect(cfg["host"], cfg["port"], keepalive=60)
    client.loop_start()
    try:
        if not connected.wait(10) or not subscribed.wait(10):
            print("Cannot subscribe to Gateway results")
            return 2
        info = client.publish(TOPIC_COMMAND_REQUEST, json.dumps(request), qos=1, retain=False)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            print(f"Cannot submit command: {info.rc}")
            return 2
        print("COMMAND:", json.dumps(request, ensure_ascii=False))
        if not completed.wait(args.wait):
            print("No final ACK observed before CLI deadline; inspect Gateway SQLite")
            return 3
        return 0 if outcome["status"] in {"acked", "late_acked"} else 4
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    raise SystemExit(main())
