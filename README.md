# Smart Home Security and Environmental Monitoring

This is a smart home system with two jobs: checking who comes to the front door, and watching the indoor temperature and humidity. It runs on two YoloUNO (ESP32-S3) boards, a laptop that acts as the local IoT gateway, and the CoreIOT cloud.

- **Door security.** An infrared distance sensor at the door notices when someone approaches. The laptop then takes webcam frames, finds people with YOLOv8n and checks their faces against the enrolled household members. The door board's RGB LED blinks green for a known person and red for someone it cannot verify, and CoreIOT raises an *Intruder* alarm for the red case.
- **Environmental monitoring.** A DHT20 sensor reports temperature and humidity every 2 seconds. CoreIOT raises a *High Humidity* alarm above 75 %.
- **Monitoring and control.** Readings and events can be viewed and controlled on the door board's own web page, on the local dashboard on the laptop, and on the CoreIOT dashboard.

| Part | Hardware / runtime | Job | Course elements |
| --- | --- | --- | --- |
| `Node_ENV` | YoloUNO #1 + DHT20 (I2C) | Reads temperature and humidity and sends them to `Node_DOOR` over ESP-NOW | T06 |
| `Node_DOOR` | YoloUNO #2 + Sharp GP2Y0A02YK0F (analog) + on-board NeoPixel | Filters the distance, serves the on-device web page, forwards both boards' data over MQTT, reports door events, drives the LED | T06, T07 |
| `Gateway` | Laptop: Python 3, Mosquitto, webcam | Stores data in SQLite, runs face recognition on each door event, serves the local dashboard, syncs with CoreIOT and relays its commands to the boards | T08, T09, T10, N06 |
| `CoreIOT` | CoreIOT cloud | Remote dashboard with LED control, rule chain and alarms | T11, T12, T13 |

The data flow, MQTT topics and design decisions are in [Docs/architecture.md](Docs/architecture.md). Wiring and a photo of the boards are in [Docs/hardware.md](Docs/hardware.md). Screenshots of each interface and what the LED and alarms mean are in [Docs/demo.md](Docs/demo.md). [TREE.md](TREE.md) describes each folder.

## Requirements

- Two YoloUNO boards, a DHT20 module, a Sharp GP2Y0A02YK0F sensor and USB-C cables.
- A 2.4 GHz Wi-Fi network shared by the laptop and `Node_DOOR`. ESP-NOW only works when both boards use that network's channel.
- A Windows laptop with a webcam, [Python 3.11 or newer](https://www.python.org/downloads/), [Mosquitto](https://mosquitto.org/download/) and [PlatformIO](https://platformio.org/install) (VS Code extension or CLI).
- A CoreIOT account for the cloud part. Everything else runs without it.

Run every command from the repository root in PowerShell.

## 1. Configure the network

Both firmware projects read one shared file, `Shared/network_config.h`. Git ignores it, so Wi-Fi passwords and IP addresses stay out of the repository.

```powershell
Copy-Item Shared/network_config.example.h Shared/network_config.h
```

Fill in the copy:

| Constant | Value |
| --- | --- |
| `wifiSsid`, `wifiPassword` | The 2.4 GHz network the laptop is on |
| `espNowChannel` | That network's channel (`netsh wlan show interfaces` prints it) |
| `mqttHost` | The laptop's IPv4 address from `ipconfig` |
| `mqttUser`, `mqttPassword` | Keep `iot_group` and choose a password now; section 4 creates the broker account from the same password |
| `doorMac` | `Node_DOOR`'s Wi-Fi MAC. Leave the example value for now; section 2 shows where to read it |

After changing boards or networks, edit this file and flash again; no source file needs to change.

## 2. Build and flash the boards

```powershell
pio run -d Node_DOOR -t upload
pio device monitor -b 9600
```

Once `Node_DOOR` joins Wi-Fi it prints a line such as `Wi-Fi STA MAC: A4:CB:8F:F1:31:F8`. Enter those six bytes in `doorMac` in the same `0xNN` form as the example (`{0xA4, 0xCB, 0x8F, 0xF1, 0x31, 0xF8}`), then flash `Node_ENV`:

```powershell
pio run -d Node_ENV -t upload
pio device monitor -b 115200
```

With several boards plugged in, add `--upload-port COMx` to the upload and `-p COMx` to the monitor. The door board's web page is at the `http://` address shown in its serial log.

## 3. Set up CoreIOT

Skip this section to run without the cloud.

1. Create a device named `Laptop_Gateway` with **Is gateway** enabled and put its access token in `Gateway/config/config.local.json` (section 4). The Gateway creates the child devices `YoloUNO_Env` and `YoloUNO_Door` as soon as it connects, so complete section 4 first, let the Gateway connect once, then come back for steps 2 and 3.
2. Under **Rule chains**, import `CoreIOT/rulechains/env_security_alarms.json`, then `CoreIOT/rulechains/root_rule_chain.json`. In the root chain, point the **Security Alarms** node at the imported *Env Security Alarms* chain and make the root chain the default.
3. Under **Dashboards**, import `CoreIOT/dashboards/smart_home_security.json`. The export refers to devices by the original tenant's IDs, so open each widget and select the device again: `YoloUNO_Env` for the temperature gauge, humidity card and line chart; `YoloUNO_Door` for the distance and identity cards, the three LED buttons and the RPC debug terminal. Point the **All nodes** entity alias, used by the alarms table, at both devices.

## 4. Install and start the Gateway

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-ai.txt
.\.venv\Scripts\python.exe -m Gateway.tools.setup_ai_models
```

Create `Gateway/config/config.local.json`. Git ignores it; its values override `Gateway/config/config.json`:

```json
{
  "mqtt": {"password": "same value as mqttPassword"},
  "ai": {"enabled": true, "camera_index": 0},
  "coreiot": {"enabled": true, "access_token": "CoreIOT gateway device token"}
}
```

Use the `Laptop_Gateway` token from section 3. Set `coreiot.enabled` to `false` to run without the cloud, or `ai.enabled` to `false` to run without the webcam.

Create the broker account, then run Mosquitto, the Gateway and the dashboard, each in its own window:

```powershell
.\.venv\Scripts\python.exe -m Gateway.tools.sync_mosquitto_password "C:\Program Files\mosquitto\mosquitto_passwd.exe"
& "C:\Program Files\mosquitto\mosquitto.exe" -c Infrastructure/mosquitto/mosquitto.conf -v
.\.venv\Scripts\python.exe -m Gateway.app.main
.\.venv\Scripts\python.exe -m Gateway.app.dashboard
```

The local dashboard is at <http://127.0.0.1:8080/>.

## 5. Running the demo

1. **Enroll household members.** On the local dashboard, under **Enroll a known person**, enter a name, tick the consent box, capture 2–3 photos and press **Save person**. Face data stays on the laptop.
2. **Approach the door.** With monitoring on, walk closer than the threshold set on the door web page (50 cm by default). To trigger again, step back at least 5 cm beyond the threshold first.
3. **Check the result** on the local dashboard's **Automatic camera recognition** panel and on the door LED. If a photo is shown, press **Mark as seen** to clear it.
4. **Switch monitoring off or change the threshold** on the door web page and press **Save settings**.
5. **Control the LED remotely** with the red, green and off buttons on the CoreIOT dashboard, or from the laptop:

   ```powershell
   .\.venv\Scripts\python.exe -m Gateway.tools.send_command --device door --command set_led --color green
   ```
