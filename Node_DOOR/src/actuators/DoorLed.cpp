#include "DoorLed.h"

#include <Adafruit_NeoPixel.h>
#include <ArduinoJson.h>
#include <cstring>

namespace {

// Match the working lab2 setup: NEO is GPIO45; GPIO48 is the separate LED.
constexpr int neoPixelPin = 45;
constexpr unsigned long blinkIntervalMs = 250;
constexpr unsigned long blinkDurationMs = 60000;
constexpr size_t maxRequestIdLength = 128;
Adafruit_NeoPixel pixel(1, neoPixelPin, NEO_GRB + NEO_KHZ800);
PubSubClient* mqttClient = nullptr;

struct CommandResult {
    char requestId[maxRequestIdLength + 1]{};
    bool applied = false;
    bool pending = false;
};

// shortcut: the last eight results survive reconnects, but not a board restart.
CommandResult results[8];
size_t nextResult = 0;
char activeRequest[maxRequestIdLength + 1]{};
uint32_t blinkColor = 0;
bool blinkOn = false;
unsigned long blinkStartedMs = 0;
unsigned long lastBlinkMs = 0;

void saveResult(const char* requestId, bool applied) {
    CommandResult& result = results[nextResult];
    std::strcpy(result.requestId, requestId);
    result.applied = applied;
    result.pending = true;
    nextResult = (nextResult + 1) % (sizeof(results) / sizeof(results[0]));
}

void receiveCommand(char* topic, uint8_t* payload, unsigned int length) {
    if (std::strcmp(topic, "home/door/cmd") != 0 || length > 1024) {
        return;
    }
    JsonDocument command;
    if (deserializeJson(command, payload, length)) {
        Serial.println("[LED] Ignored invalid command JSON");
        return;
    }
    const char* deviceId = command["device_id"] | "";
    const char* requestId = command["request_id"] | "";
    const size_t requestLength = std::strlen(requestId);
    if (std::strcmp(deviceId, "door-01") != 0 || requestLength < 8 ||
        requestLength > maxRequestIdLength) {
        Serial.println("[LED] Ignored invalid device_id or request_id");
        return;
    }
    for (CommandResult& result : results) {
        if (std::strcmp(requestId, result.requestId) == 0) {
            result.pending = true;  // Retry the ACK without blinking again.
            return;
        }
    }
    const char* action = command["command"] | "";
    const char* color = command["color"] | "";
    const bool red = std::strcmp(color, "red") == 0;
    const bool green = std::strcmp(color, "green") == 0;
    const bool off = std::strcmp(color, "off") == 0 || std::strcmp(color, "neutral") == 0;
    if (!command["schema_version"].is<int>() || command["schema_version"].as<int>() != 1 ||
        std::strcmp(action, "set_led") != 0 || (!red && !green && !off)) {
        saveResult(requestId, false);
        Serial.println("[LED] Rejected unsupported command or color");
        return;
    }
    if (off) {
        stopDoorLed();
        saveResult(requestId, true);
        Serial.printf("[LED] OFF request=%s\n", requestId);
        return;
    }
    std::strcpy(activeRequest, requestId);
    blinkColor = red ? pixel.Color(255, 0, 0) : pixel.Color(0, 255, 0);
    blinkOn = true;
    blinkStartedMs = millis();
    lastBlinkMs = blinkStartedMs;
    pixel.setPixelColor(0, blinkColor);
    pixel.show();
    // Applied means the blink has started, not that its 60-second duration has finished.
    saveResult(requestId, true);
    Serial.printf("[LED] Blink %s for 60 seconds request=%s\n", color, requestId);
}

} // namespace

void beginDoorLed(PubSubClient& client) {
    mqttClient = &client;
    // Allow the full command and escaped request_id in its JSON acknowledgment.
    if (!client.setBufferSize(1536)) {
        Serial.println("[LED] MQTT buffer allocation failed");
    }
    client.setCallback(receiveCommand);
    pixel.begin();
    pixel.setBrightness(48);
    pixel.clear();
    pixel.show();
}

void stopDoorLed() {
    activeRequest[0] = '\0';
    pixel.clear();
    pixel.show();
}

void serviceDoorLed(unsigned long now) {
    if (activeRequest[0] != '\0') {
        if (now - blinkStartedMs >= blinkDurationMs) {
            Serial.printf("[LED] Completed 60-second blink request=%s\n", activeRequest);
            stopDoorLed();
        } else if (now - lastBlinkMs >= blinkIntervalMs) {
            lastBlinkMs = now;
            blinkOn = !blinkOn;
            pixel.setPixelColor(0, blinkOn ? blinkColor : 0);
            pixel.show();
        }
    }
    if (!mqttClient->connected()) {
        return;
    }
    for (CommandResult& result : results) {
        if (!result.pending) {
            continue;
        }
        JsonDocument state;
        state["schema_version"] = 1;
        state["device_id"] = "door-01";
        state["request_id"] = result.requestId;
        state["applied"] = result.applied;
        char message[1024];
        serializeJson(state, message, sizeof(message));
        if (mqttClient->publish("home/door/state", message, false)) {
            result.pending = false;
            Serial.printf("[LED] ACK applied=%s request=%s\n",
                          result.applied ? "true" : "false", result.requestId);
        }
    }
}
