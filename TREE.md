# Repository layout

Build output, editor settings, virtual environments, runtime data and model files are left out; `.gitignore` keeps them out of Git.

```text
.
├── Node_DOOR/                      YoloUNO #2: door sensor, web page, MQTT, LED
│   ├── boards/yolo_uno.json        PlatformIO board definition
│   ├── platformio.ini
│   ├── src/
│   │   ├── main.cpp                Wi-Fi, MQTT, trigger logic, serial status line
│   │   ├── sensors/DoorDistance.*  Sharp GP2Y0A02YK0F: Hampel filter + mV-to-cm table
│   │   ├── web/DoorWebServer.*     On-device web page and /api/status, /api/settings (T07)
│   │   ├── communications/DoorEspNow.*  ESP-NOW receiver for Node_ENV readings (T06)
│   │   └── actuators/DoorLed.*     NeoPixel commands from home/door/cmd and their ACKs
│   └── test/host/distance_filter.cpp  Filter test that runs on a PC with g++
├── Node_ENV/                       YoloUNO #1: temperature and humidity
│   ├── boards/yolo_uno.json
│   ├── platformio.ini
│   └── src/
│       ├── main.cpp                Reads DHT20 every 2 s and sends it
│       ├── sensors/Dht20Sensor.*   DHT20 over I2C (SDA 11, SCL 12)
│       └── communications/EnvEspNow.*  ESP-NOW sender to Node_DOOR (T06)
├── Shared/
│   ├── contracts/EnvReading.h      ESP-NOW payload used by both boards
│   └── network_config.example.h    Wi-Fi, channel, broker and MAC template; copy to network_config.h
├── Gateway/                        Laptop gateway (Python)
│   ├── app/
│   │   ├── main.py                 MQTT intake, validation, commands and ACK tracking (T08)
│   │   ├── mqtt/                   Topic contract and Paho client
│   │   ├── storage/database.py     SQLite: telemetry, events, commands, cloud outbox (N06)
│   │   ├── ai/                     YOLOv8n person detection + YuNet/SFace face check (T09)
│   │   ├── coreiot/                CoreIOT gateway MQTT bridge and RPC translation (T08)
│   │   └── dashboard/              Local dashboard on 127.0.0.1:8080 (T10, N06)
│   ├── config/
│   │   ├── config.json             Public defaults
│   │   └── runtime.py              Merges config.json with the ignored config.local.json
│   ├── tools/                      Command-line helpers: models, enrollment, commands, DB queries
│   └── tests/                      Unit tests
├── CoreIOT/
│   ├── dashboards/smart_home_security.json  Dashboard: readings, alarms table, LED buttons (T11)
│   └── rulechains/                 Root rule chain + Env Security Alarms (T12, T13)
├── Infrastructure/mosquitto/mosquitto.conf  Local broker: port 1883, password required
├── Docs/
│   ├── architecture.md             Diagrams, data flow, MQTT topics, design decisions
│   ├── hardware.md                 Wiring, power and a photo of the boards
│   ├── demo.md                     Screenshots of the three interfaces, LED and alarm meanings
│   └── images/                     Board photo and screenshots of the three dashboards
├── requirements.txt                Gateway core (paho-mqtt)
├── requirements-ai.txt             Gateway AI (ultralytics, opencv-python, numpy)
├── README.md
└── TREE.md
```
