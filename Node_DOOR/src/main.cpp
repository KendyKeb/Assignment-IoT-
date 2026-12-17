#include <Arduino.h>
#include <ArduinoJson.h>
#include <PubSubClient.h>
#include <WiFi.h>
#include <cstdio>
#include <esp_random.h>

#include "web/DoorWebServer.h"
#include "communications/DoorEspNow.h"
#include "actuators/DoorLed.h"
#include "../../Shared/network_config.h"

namespace {

constexpr int distanceSensorPin = 1;
constexpr unsigned long distanceSampleIntervalMs = 20;
constexpr unsigned long doorTelemetryIntervalMs = 1000;
constexpr unsigned long wifiRetryIntervalMs = 5000;
constexpr unsigned long espNowRetryIntervalMs = 5000;
constexpr unsigned long mqttRetryIntervalMs = 5000;

constexpr char doorEventTopic[] = "home/door/event";
constexpr char doorTelemetryTopic[] = "home/door/telemetry";
constexpr char envTelemetryTopic[] = "home/env/telemetry";
constexpr char doorDeviceId[] = "door-01";
constexpr char envDeviceId[] = "env-01";

DoorWebState door;
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);

bool ready = true;
bool doorWebStarted = false;
bool espNowStarted = false;
unsigned long lastDistanceSampleMs = 0;
unsigned long lastDoorTelemetryMs = 0;
unsigned long lastWifiRetryMs = 0;
unsigned long lastEspNowRetryMs = 0;
unsigned long lastMqttRetryMs = 0;

bool publishJson(const char* topic, const JsonDocument& payload) {
    char message[160];
    serializeJson(payload, message);
    return mqtt.publish(topic, message);
}

void publishEnvReading(const EnvReading& reading) {
    JsonDocument payload;
    payload["schema_version"] = 1;
    payload["device_id"] = envDeviceId;
    payload["temperature"] = reading.temperatureC;
    payload["humidity"] = reading.humidityPercent;
    if (!publishJson(envTelemetryTopic, payload)) {
        Serial.println("[MQTT] Failed to publish ENV telemetry");
    }
}

void publishDoorTelemetry(float distanceCm, bool near) {
    JsonDocument payload;
    payload["schema_version"] = 1;
    payload["device_id"] = doorDeviceId;
    payload["distance_cm"] = distanceCm;
    payload["near"] = near;
    if (!publishJson(doorTelemetryTopic, payload)) {
        Serial.println("[MQTT] Failed to publish DOOR telemetry");
    }
}

bool publishDoorTriggered(float distanceCm) {
    // The Gateway uses this ID to distinguish separate visits, including after reboot.
    char eventId[32];
    std::snprintf(eventId, sizeof(eventId), "%s-%08lx%08lx", doorDeviceId,
                  static_cast<unsigned long>(esp_random()),
                  static_cast<unsigned long>(esp_random()));
    JsonDocument payload;
    payload["schema_version"] = 1;
    payload["device_id"] = doorDeviceId;
    payload["event_id"] = eventId;
    payload["event"] = "door_triggered";
    payload["distance_cm"] = distanceCm;
    return publishJson(doorEventTopic, payload);
}

void connectDoorWiFi() {
    const int count = WiFi.scanNetworks(false, false, false, 300, espNowChannel, wifiSsid);
    int best = -1;
    for (int i = 0; i < count; ++i) {
        if (WiFi.SSID(i) == wifiSsid && WiFi.channel(i) == espNowChannel &&
            (best < 0 || WiFi.RSSI(i) > WiFi.RSSI(best))) {
            best = i;
        }
    }

    uint8_t bssid[6];
    const bool found = best >= 0 && WiFi.BSSID(best, bssid) != nullptr;
    WiFi.scanDelete();
    if (found) {
        // The channel hint alone can still let the driver choose a different AP.
        WiFi.begin(wifiSsid, wifiPassword, espNowChannel, bssid);
    } else {
        Serial.printf("[Wi-Fi] %s not found on ESP-NOW channel %u\n", wifiSsid, espNowChannel);
    }
}

void serviceNetwork(unsigned long now) {
    if (WiFi.status() != WL_CONNECTED || WiFi.channel() != espNowChannel) {
        if (now - lastWifiRetryMs >= wifiRetryIntervalMs) {
            lastWifiRetryMs = now;
            WiFi.disconnect();
            connectDoorWiFi();
        }
        return;
    }

    if (!doorWebStarted) {
        beginDoorWebServer(door);
        doorWebStarted = true;
        Serial.print("Door web server: http://");
        Serial.println(WiFi.localIP());
        Serial.printf("Wi-Fi STA MAC: %s, channel: %d\n", WiFi.macAddress().c_str(),
                      static_cast<int>(WiFi.channel()));
    }

    if (!espNowStarted && now - lastEspNowRetryMs >= espNowRetryIntervalMs) {
        lastEspNowRetryMs = now;
        espNowStarted = beginDoorEspNow();
        Serial.println(espNowStarted ? "ESP-NOW ready" : "ESP-NOW init failed, retrying");
    }
    handleDoorWebServer();

    if (!mqtt.connected() && now - lastMqttRetryMs >= mqttRetryIntervalMs) {
        lastMqttRetryMs = now;
        if (!mqtt.connect("node-door", mqttUser, mqttPassword)) {
            Serial.println(mqtt.state());
        } else if (!mqtt.subscribe("home/door/cmd", 1)) {
            Serial.println("[LED] Cannot subscribe to door commands; retrying MQTT");
            mqtt.disconnect();
        } else {
            Serial.println("[LED] Subscribed to home/door/cmd");
        }
    }
    if (mqtt.connected()) {
        mqtt.loop();
    }
}

} // namespace

void setup() {
    Serial.begin(9600);
    beginDoorLed(mqtt);
    WiFi.mode(WIFI_STA);
    WiFi.setSleep(false);
    WiFi.setAutoReconnect(false);
    const unsigned long now = millis();
    lastWifiRetryMs = now - wifiRetryIntervalMs;
    lastEspNowRetryMs = now - espNowRetryIntervalMs;
    lastMqttRetryMs = now - mqttRetryIntervalMs;
    lastDistanceSampleMs = now - distanceSampleIntervalMs;
    loadDoorSettings(door);
    wifiClient.setConnectionTimeout(1000);
    mqtt.setSocketTimeout(1);
    mqtt.setServer(mqttHost, mqttPort);
}

void loop() {
    const unsigned long now = millis();
    if (now - lastDistanceSampleMs >= distanceSampleIntervalMs) {
        lastDistanceSampleMs = now;
        door.distanceCm = filteredDistanceCm(analogReadMilliVolts(distanceSensorPin));
    }

    EnvReading reading{};
    const bool hasNewEnvReading = readDoorEspNow(reading);
    if (hasNewEnvReading) {
        door.temperatureC = reading.temperatureC;
        door.humidityPercent = reading.humidityPercent;
        door.hasEnvironmentReading = true;
        Serial.printf("ENV: %.1f C, %.1f %%\n", reading.temperatureC, reading.humidityPercent);
    }

    serviceNetwork(now);
    serviceDoorLed(millis());
    if (hasNewEnvReading && mqtt.connected()) {
        publishEnvReading(reading);
    }

    static bool wasMonitoring = door.monitoringEnabled;
    if (wasMonitoring && !door.monitoringEnabled) {
        stopDoorLed();  // End a blink left over from a visit before monitoring was turned off.
    }
    wasMonitoring = door.monitoringEnabled;
    const int rearmThresholdCm = door.detectThresholdCm + doorRearmMarginCm;
    if (!door.monitoringEnabled || door.distanceCm >= rearmThresholdCm) {
        ready = true;
    }

    const bool validDistance = isDoorDistanceInRange(door.distanceCm);
    const bool near = validDistance && door.distanceCm <= door.detectThresholdCm;
    const bool mqttReady = WiFi.status() == WL_CONNECTED && mqtt.connected();
    if (door.monitoringEnabled && ready && near && mqttReady) {
        if (publishDoorTriggered(door.distanceCm)) {
            ready = false;
        }
    }

    if (validDistance && mqttReady && now - lastDoorTelemetryMs >= doorTelemetryIntervalMs) {
        lastDoorTelemetryMs = now;
        publishDoorTelemetry(door.distanceCm, near);
    }

    // Periodic status line for the Serial Monitor: distance, web address, MQTT link.
    static unsigned long lastStatusLogMs = 0;
    if (now - lastStatusLogMs >= 2000) {
        lastStatusLogMs = now;
        if (WiFi.status() == WL_CONNECTED) {
            Serial.printf("[DOOR] distance=%.1f cm near=%s | web=http://%s | mqtt=%s\n",
                          door.distanceCm, near ? "yes" : "no",
                          WiFi.localIP().toString().c_str(),
                          mqtt.connected() ? "connected" : "disconnected");
        } else {
            Serial.printf("[DOOR] distance=%.1f cm near=%s | Wi-Fi not connected\n",
                          door.distanceCm, near ? "yes" : "no");
        }
    }
}
