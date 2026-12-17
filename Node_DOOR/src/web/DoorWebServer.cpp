#include "DoorWebServer.h"

#include <ArduinoJson.h>
#include <Preferences.h>
#include <WebServer.h>

namespace {

constexpr int maximumDetectThresholdCm = maximumDoorDistanceCm - doorRearmMarginCm;
const char* requestHeaders[] = {"Content-Type"};

WebServer server(80);
Preferences settings;

const char page[] PROGMEM = R"HTML(<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Door monitor</title>
  <style>
    :root { color-scheme: light; font: 1rem/1.55 system-ui, sans-serif; color: #172834; background: #edf4f5; }
    body { max-width: 40rem; margin: 0 auto; padding: 2rem 1rem; }
    h1 { margin: 0 0 1rem; } h2 { font-size: 1.15rem; margin: 0 0 .65rem; }
    section { background: white; border: 1px solid #c6d8dc; border-radius: .75rem; padding: 1rem 1.25rem; margin-bottom: 1rem; }
    dl { display: grid; grid-template-columns: 1fr 1fr; gap: .65rem; margin: 0; }
    dd { margin: 0; font-weight: 600; }
    fieldset { border: 0; padding: 0; margin: 0; }
    label { display: block; margin: .65rem 0; }
    input, button { font: inherit; }
    input[type=number] { width: 5.5rem; margin-left: .4rem; }
    button { padding: .45rem .8rem; background: #075960; color: white; border: 0; border-radius: .35rem; }
    button:disabled { opacity: .55; }
    :focus-visible { outline: 3px solid #1654a5; outline-offset: 3px; }
    #feedback { margin: .65rem 0 0; }
  </style>
</head>
<body>
  <h1>Door monitor</h1>
  <section>
    <h2>Readings</h2>
    <dl>
      <dt>Distance</dt><dd id="distance">Loading…</dd>
      <dt>Temperature</dt><dd id="temperature">Loading…</dd>
      <dt>Humidity</dt><dd id="humidity">Loading…</dd>
      <dt>Monitoring</dt><dd id="active">Loading…</dd>
    </dl>
    <p id="connection" role="status"></p>
  </section>
  <section>
    <h2>Settings</h2>
    <form id="settings">
      <fieldset id="controls" disabled>
        <label><input id="monitoring" type="checkbox"> Enable door monitoring</label>
        <label>Trigger threshold (cm)<input id="threshold" type="number" step="1" required></label>
        <button id="save" type="submit">Save settings</button>
      </fieldset>
    </form>
    <p id="feedback" role="status"></p>
  </section>
  <script>
    const byId = (id) => document.getElementById(id);
    const threshold = byId('threshold');
    const monitoring = byId('monitoring');
    const controls = byId('controls');
    const save = byId('save');
    const distanceDisplayDeadbandCm = 2;
    let displayedDistanceCm = null;
    let lastSavedSettings = null;

    function fillSettings(state) {
      threshold.min = state.minimumThresholdCm;
      threshold.max = state.maximumThresholdCm;
      threshold.value = state.detectThresholdCm;
      monitoring.checked = state.monitoringEnabled;
      controls.disabled = false;
    }

    function renderStatus(state) {
      const distanceCm = state.distanceCm;
      if (distanceCm === null || displayedDistanceCm === null ||
          Math.abs(distanceCm - displayedDistanceCm) >= distanceDisplayDeadbandCm) {
        displayedDistanceCm = distanceCm;
        byId('distance').textContent = distanceCm === null ? 'Out of range' : distanceCm.toFixed(1) + ' cm';
      }
      byId('temperature').textContent = state.temperatureC === null ? 'No data yet' : state.temperatureC.toFixed(1) + ' °C';
      byId('humidity').textContent = state.humidityPercent === null ? 'No data yet' : state.humidityPercent.toFixed(1) + ' %';
      byId('active').textContent = state.monitoringEnabled ? 'On (' + state.detectThresholdCm + ' cm)' : 'Off';
    }

    async function refreshStatus() {
      const savedAtStart = lastSavedSettings;
      try {
        const response = await fetch('/api/status');
        if (!response.ok) throw new Error();
        const state = await response.json();
        if (savedAtStart !== lastSavedSettings) return;
        renderStatus(state);
        if (controls.disabled) fillSettings(state);
        if (lastSavedSettings && (state.monitoringEnabled !== lastSavedSettings.monitoringEnabled ||
            state.detectThresholdCm !== lastSavedSettings.detectThresholdCm)) {
          lastSavedSettings = null;
          if (!save.disabled) byId('feedback').textContent = 'Settings were changed on the board.';
        }
        byId('connection').textContent = '';
      } catch {
        byId('active').textContent = 'Unknown (disconnected)';
        byId('connection').textContent = 'Lost connection to the door node.';
      } finally {
        setTimeout(refreshStatus, 500);
      }
    }

    byId('settings').addEventListener('submit', async (event) => {
      event.preventDefault();
      save.disabled = true;
      byId('feedback').textContent = 'Saving…';
      try {
        const response = await fetch('/api/settings', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({
            monitoringEnabled: monitoring.checked,
            detectThresholdCm: threshold.valueAsNumber
          })
        });
        if (!response.ok) throw new Error();
        const state = await response.json();
        lastSavedSettings = state;
        fillSettings(state);
        renderStatus(state);
        byId('feedback').textContent = 'Settings saved.';
      } catch {
        byId('feedback').textContent = 'Could not save settings.';
      } finally {
        save.disabled = false;
      }
    });

    refreshStatus();
  </script>
</body>
</html>)HTML";

void sendJson(int code, const JsonDocument& data) {
    String body;
    serializeJson(data, body);
    server.sendHeader("Cache-Control", "no-store");
    server.send(code, "application/json", body);
}

void sendStatus(const DoorWebState& state) {
    JsonDocument data;
    data["distanceCm"] = nullptr;
    data["temperatureC"] = nullptr;
    data["humidityPercent"] = nullptr;
    if (isDoorDistanceInRange(state.distanceCm)) {
        data["distanceCm"] = state.distanceCm;
    }
    if (state.hasEnvironmentReading) {
        data["temperatureC"] = state.temperatureC;
        data["humidityPercent"] = state.humidityPercent;
    }
    data["monitoringEnabled"] = state.monitoringEnabled;
    data["detectThresholdCm"] = state.detectThresholdCm;
    data["minimumThresholdCm"] = minimumDoorDistanceCm;
    data["maximumThresholdCm"] = maximumDetectThresholdCm;
    sendJson(200, data);
}

void sendError(int code, const char* message) {
    JsonDocument data;
    data["error"] = message;
    sendJson(code, data);
}

void updateSettings(DoorWebState& state) {
    if (!server.header("Content-Type").equalsIgnoreCase("application/json")) {
        sendError(415, "Expected application/json");
        return;
    }

    const String body = server.arg("plain");
    JsonDocument request;
    if (body.length() > 128 || deserializeJson(request, body) ||
        !request["monitoringEnabled"].is<bool>() || !request["detectThresholdCm"].is<int>()) {
        sendError(400, "Invalid settings");
        return;
    }

    const int thresholdCm = request["detectThresholdCm"].as<int>();
    if (thresholdCm < minimumDoorDistanceCm || thresholdCm > maximumDetectThresholdCm) {
        sendError(400, "Threshold out of range");
        return;
    }

    state.monitoringEnabled = request["monitoringEnabled"].as<bool>();
    state.detectThresholdCm = thresholdCm;
    // Preferences skips the flash write when the stored value is unchanged.
    settings.putBool("monitoring", state.monitoringEnabled);
    settings.putInt("thresholdCm", thresholdCm);
    Serial.printf("[Door Web] Settings applied: monitoring=%s, threshold=%d cm\n",
                  state.monitoringEnabled ? "ON" : "OFF", state.detectThresholdCm);
    sendStatus(state);
}

} // namespace

void loadDoorSettings(DoorWebState& state) {
    settings.begin("door");
    state.monitoringEnabled = settings.getBool("monitoring", state.monitoringEnabled);
    const int thresholdCm = settings.getInt("thresholdCm", state.detectThresholdCm);
    if (thresholdCm >= minimumDoorDistanceCm && thresholdCm <= maximumDetectThresholdCm) {
        state.detectThresholdCm = thresholdCm;
    }
    Serial.printf("[Door Web] Loaded settings: monitoring=%s, threshold=%d cm\n",
                  state.monitoringEnabled ? "ON" : "OFF", state.detectThresholdCm);
}

void beginDoorWebServer(DoorWebState& state) {
    server.collectHeaders(requestHeaders, 1);
    server.on("/", HTTP_GET, []() {
        server.send_P(200, "text/html; charset=utf-8", page);
    });
    server.on("/api/status", HTTP_GET, [&state]() {
        sendStatus(state);
    });
    server.on("/api/settings", HTTP_POST, [&state]() {
        updateSettings(state);
    });
    server.begin();
}

void handleDoorWebServer() {
    server.handleClient();
}