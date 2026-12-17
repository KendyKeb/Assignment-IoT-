# Architecture

The system has one job: tell whoever is watching whether the person at the door is someone they know. Everything else (temperature, humidity, the cloud dashboard) rides on the same path.

```mermaid
flowchart LR
    DHT[DHT20] -- I2C --> ENV[Node_ENV<br/>YoloUNO #1]
    ENV -- "ESP-NOW<br/>EnvReading" --> DOOR[Node_DOOR<br/>YoloUNO #2]
    SHARP[Sharp GP2Y0A02YK0F] -- analog --> DOOR
    DOOR -- NeoPixel --> LED((LED))
    DOOR -. "HTTP :80" .- PHONE[Browser<br/>door web page]
    DOOR <-- "MQTT :1883<br/>Wi-Fi" --> MQ[Mosquitto]
    subgraph Laptop
        MQ <--> GW[Gateway<br/>main.py]
        GW <--> DB[(SQLite)]
        GW --> AI[AI worker<br/>YOLOv8n + SFace]
        CAM[Webcam] --> AI
        DB --> DASH[Local dashboard<br/>:8080]
    end
    GW <-- "MQTT gateway API<br/>telemetry / RPC" --> CORE[CoreIOT<br/>dashboard + rule chain]
```

## Data flow

1. `Node_ENV` reads the DHT20 every 2 seconds and sends an 8-byte `EnvReading` (temperature °C, humidity %) to `Node_DOOR` by ESP-NOW unicast. It never joins Wi-Fi; it transmits on the channel set in `Shared/network_config.h`.
2. `Node_DOOR` is connected to the same Wi-Fi as the laptop, on that same channel. It samples the Sharp sensor every 20 ms, filters the reading, and publishes:
   - its distance to `home/door/telemetry` once per second while the reading is within 20–150 cm (a clear doorway sends nothing),
   - each ESP-NOW reading it receives to `home/env/telemetry`, tagged `env-01`,
   - one `door_triggered` event to `home/door/event` when the distance drops below the threshold while monitoring is on.
3. The Gateway validates every message against the topic contract (`Gateway/app/mqtt/contracts.py`), stores it in SQLite and queues it for CoreIOT.
4. A `door_triggered` event creates an AI job. A worker thread opens the webcam, takes 3 frames 0.15 s apart, finds people with YOLOv8n and checks each face with YuNet + SFace against the enrolled gallery.
5. The Gateway stores the result as a `home/ai/event`, then publishes `set_led` to `home/door/cmd`. `Node_DOOR` blinks the NeoPixel and acknowledges on `home/door/state`. The Gateway matches the acknowledgment to the request and marks it `acked`, or `timeout` after 10 seconds.
6. The CoreIOT bridge sends queued telemetry and events to the CoreIOT gateway device, which spreads them over the child devices `YoloUNO_Env` and `YoloUNO_Door`. RPCs from the CoreIOT dashboard take the reverse path through step 5.

```mermaid
sequenceDiagram
    participant D as Node_DOOR
    participant B as Mosquitto
    participant G as Gateway
    participant A as AI worker
    participant C as CoreIOT
    D->>B: home/door/event (door_triggered)
    B->>G: door_triggered
    G->>G: save event, create AI job
    G-->>C: event telemetry
    G->>A: job
    A->>A: 3 webcam frames, YOLOv8n, YuNet + SFace
    A->>G: identity_status
    G->>G: save home/ai/event
    G-->>C: identity telemetry
    G->>B: home/door/cmd (set_led green/red/off/neutral)
    B->>D: set_led
    D->>D: blink NeoPixel 60 s
    D->>B: home/door/state (applied)
    B->>G: ACK, request marked acked
```

## MQTT topics

Payloads are JSON. Messages to and from the boards carry `"schema_version": 1`, and the board rejects a command without it. The broker requires a username and password. The examples show the fields the receiver checks; `…` marks shortened IDs.

| Topic | Publisher | Example payload |
| --- | --- | --- |
| `home/env/telemetry` | Node_DOOR (on behalf of Node_ENV) | `{"device_id":"env-01","temperature":28.4,"humidity":67.9}` |
| `home/door/telemetry` | Node_DOOR | `{"device_id":"door-01","distance_cm":63.2,"near":false}` |
| `home/door/event` | Node_DOOR | `{"device_id":"door-01","event":"door_triggered","event_id":"door-01-1a2b…","distance_cm":42.0}` |
| `home/ai/event` | Gateway, internally (stored and sent to CoreIOT, not published on the broker) | `{"schema_version":1,"device_id":"gateway-ai","event_id":"ai-…","event":"person_detected","identity_status":"unverified","person_count":1,"trigger_event_id":"door-01-1a2b…"}` |
| `home/door/cmd` | Gateway | `{"schema_version":1,"device_id":"door-01","request_id":"ai-led-…","command":"set_led","color":"red"}` |
| `home/door/state` | Node_DOOR | `{"schema_version":1,"device_id":"door-01","request_id":"ai-led-…","applied":true}` |
| `home/gateway/command_request` | `send_command` tool | `{"device":"door","request_id":"…","timestamp":"2026-12-16T08:00:00.000Z","command":"set_led","color":"green"}` |
| `home/gateway/command_result` | Gateway | `{"request_id":"…","status":"acked"}` |

`event_id` is random per approach, so the Gateway can drop a repeated message without dropping a second visit after a reboot.

## Identity decision

The AI result is deliberately cautious, because a wrong green light is worse than a wrong red one.

| Result | Condition | LED |
| --- | --- | --- |
| `known` | No frame was `unverified`, and in at least 2 of the 3 frames every detected person's face matched the gallery | Green |
| `unverified` | Any frame had a person whose face was missing, unclear or unmatched, or fewer than 2 frames were fully matched | Red |
| `no_person` | YOLOv8n found nobody in any frame | Off |
| `recognition_error` | Camera, model or frame failure, or a trigger older than 30 s | Off (sent as `neutral`) |

`unverified` means "not confirmed", not "intruder". Names, photos and face embeddings never leave the laptop. CoreIOT receives the event metadata: event and trigger IDs, `identity_status`, person count, the reason code and, for door events, the distance.

## Distance filtering

The Sharp GP2Y0A02YK0F updates its analog output about every 38 ms, and its supply current comes in bursts, so the raw ADC signal carries occasional readings that are hundreds of millivolts off. The first version sampled every 100 ms and took a 5-sample median, which hid most glitches but delayed a real movement by about half a second.

`Node_DOOR/src/sensors/DoorDistance.cpp` now runs three stages on each 20 ms sample:

1. **Hampel filter** over the last 11 samples (about 220 ms). A sample further than 3 × 1.4826 × MAD from the window median is replaced by the median. The threshold is clamped to 30–150 mV: the floor stops normal noise from counting as an outlier when the signal is flat (MAD = 0), and the ceiling stops a dense burst of glitches from inflating MAD until the glitches pass as real readings.
2. **Calibration table** (reference values for the GP2Y0A02YK0F): piecewise-linear interpolation from millivolts to centimetres, 20–150 cm.
3. **Exponential smoothing** (weight 0.3) inside the valid range only, so a jump to "out of range" is reported at once and the door can re-arm.

In the host test (`Node_DOOR/test/host/distance_filter.cpp`) a stationary target at 60 cm with a 3-sample glitch every 10 samples, alternating high and low, moves by 0.9 cm peak to peak. The earlier version (5-sample median at 100 ms, replaced during development) moved by 113 cm when we ran it on the same trace. A step from 60 cm to 40 cm crosses a 50 cm threshold within 15 samples (300 ms). The calibration table uses published reference points for this sensor model ([weifengdq/Sharp_GP2Y0A](https://github.com/weifengdq/Sharp_GP2Y0A)).

## Settings that survive a reset

Monitoring on/off and the threshold are stored in the ESP32's non-volatile storage (`Preferences`, namespace `door`) and only written when they change. Turning monitoring off also stops any LED blink already in progress, so the board does not show a stale verdict.
