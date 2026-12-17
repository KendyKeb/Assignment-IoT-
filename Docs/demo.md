# Interfaces and demo results

The system can be watched and controlled from three places: the web page served by `Node_DOOR`, the local dashboard on the laptop, and the CoreIOT dashboard. This page shows each one and what the door LED and the cloud alarms mean during the demo in the [README](../README.md#5-running-the-demo).

## Door board web page (T07)

`Node_DOOR` prints its address as `Door web server: http://<ip>` in the serial log at 9600 baud. The page refreshes every half second and shows the latest distance, the temperature and humidity received from `Node_ENV` over ESP-NOW, and whether door monitoring is on. **Save settings** applies the checkbox and the trigger threshold (20–145 cm); the board keeps both after a reset. If the board stops answering, the monitoring field shows *Unknown (disconnected)* rather than the last known value.

<img src="images/door-web.png" alt="Door board web page with readings and monitoring settings" width="560">

## Local Gateway dashboard (T10, N06)

`python -m Gateway.app.dashboard` serves this page at <http://127.0.0.1:8080/>. It reads the Gateway's SQLite database once per second.

- The three cards show the latest temperature, humidity and distance, marked *Near the door* when the distance is under the threshold.
- **Recent events** lists the last 30 door triggers and recognition results, filterable by type. The full history stays in SQLite.
- **Automatic camera recognition** shows the photo from the latest detection, with a box and a status per person, until **Mark as seen** is pressed. In the screenshot the latest trigger found nobody in frame, so there is no photo to show.
- **Enroll a known person** captures 2–3 webcam photos and stores the face embeddings locally. Nothing from this section is sent to CoreIOT.

![Local Gateway dashboard](images/gateway-dashboard.png)

## Door LED

After each door trigger the Gateway sends the recognition result to `Node_DOOR`, and the on-board NeoPixel blinks for 60 seconds:

| LED | Meaning |
| --- | --- |
| Green | Every face matched an enrolled person |
| Red | Someone was seen but could not be verified |
| Off | Nobody in frame, or recognition failed |

Switching monitoring off on the door web page stops any blink in progress. The CoreIOT buttons and `Gateway.tools.send_command` set the same LED directly.

## CoreIOT dashboard and alarms (T11–T13)

The dashboard (`CoreIOT/dashboards/smart_home_security.json`) shows temperature, humidity and their history from `YoloUNO_Env`, the distance and latest identity result from `YoloUNO_Door`, an alarms table, and three buttons that send `set_led` (red, green, off) to the door board through the Gateway.

![CoreIOT dashboard](images/coreiot-dashboard.png)

The rule chains in `CoreIOT/rulechains/` save all telemetry and create two alarms:

| Alarm | Severity | Raised when | Cleared when |
| --- | --- | --- | --- |
| High Humidity | Major | `humidity` > 75 | `humidity` ≤ 75 |
| Intruder | Critical | `identity` = `unverified` | Any other `identity` |
