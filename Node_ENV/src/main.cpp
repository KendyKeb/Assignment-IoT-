#include <Arduino.h>

#include "communications/EnvEspNow.h"
#include "sensors/Dht20Sensor.h"

namespace {

constexpr unsigned long sampleIntervalMs = 2000;
constexpr unsigned long espNowRetryIntervalMs = 5000;
bool espNowReady = false;
unsigned long lastEspNowRetryMs = 0;

} // namespace

void setup() {
    Serial.begin(115200);
    delay(1000);
    Serial.println(beginDht20() ? "Sensor OK" : "Sensor initialization failed");
    lastEspNowRetryMs = millis() - espNowRetryIntervalMs;
}

void loop() {
    const unsigned long now = millis();
    if (!espNowReady && now - lastEspNowRetryMs >= espNowRetryIntervalMs) {
        lastEspNowRetryMs = now;
        espNowReady = beginEnvEspNow();
    }

    EnvReading reading{};
    if (readDht20(reading)) {
        Serial.printf("Temperature: %.1f C | Humidity: %.1f %%\r\n", reading.temperatureC,
                      reading.humidityPercent);
        if (espNowReady) {
            sendEnvReading(reading);
        }
    } else {
        Serial.println("Sensor read failed");
    }
    delay(sampleIntervalMs);
}
