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
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Giám sát cửa</title>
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
  <h1>Giám sát cửa</h1>
  <section>
    <h2>Số đo</h2>
    <dl>
      <dt>Khoảng cách</dt><dd id="distance">Đang tải…</dd>
      <dt>Nhiệt độ</dt><dd id="temperature">Đang tải…</dd>
      <dt>Độ ẩm</dt><dd id="humidity">Đang tải…</dd>
      <dt>Giám sát</dt><dd id="active">Đang tải…</dd>
    </dl>
    <p id="connection" role="status"></p>
  </section>
  <section>
    <h2>Cài đặt</h2>
    <form id="settings">
      <fieldset id="controls" disabled>
        <label><input id="monitoring" type="checkbox"> Bật giám sát cửa</label>
        <label>Ngưỡng kích hoạt (cm)<input id="threshold" type="number" step="1" required></label>
        <button id="save" type="submit">Lưu cài đặt</button>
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
        byId('distance').textContent = distanceCm === null ? 'Ngoài dải đo' : distanceCm.toFixed(1) + ' cm';
      }
      byId('temperature').textContent = state.temperatureC === null ? 'Chưa có dữ liệu' : state.temperatureC.toFixed(1) + ' °C';
      byId('humidity').textContent = state.humidityPercent === null ? 'Chưa có dữ liệu' : state.humidityPercent.toFixed(1) + ' %';
      byId('active').textContent = state.monitoringEnabled ? 'Bật (' + state.detectThresholdCm + ' cm)' : 'Tắt';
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
          if (!save.disabled) byId('feedback').textContent = 'Cài đặt trên mạch đã thay đổi.';
        }
        byId('connection').textContent = '';
      } catch {
        byId('active').textContent = 'Không rõ (mất kết nối)';
        byId('connection').textContent = 'Mất kết nối với YoloUNO #2.';
      } finally {
        setTimeout(refreshStatus, 500);
      }
    }

    byId('settings').addEventListener('submit', async (event) => {
      event.preventDefault();
      save.disabled = true;
      byId('feedback').textContent = 'Đang lưu…';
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
        byId('feedback').textContent = 'Đã lưu cài đặt.';
      } catch {
        byId('feedback').textContent = 'Chưa lưu được cài đặt.';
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