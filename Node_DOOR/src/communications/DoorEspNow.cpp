#include "DoorEspNow.h"

#include <cstring>
#include <esp_now.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>

namespace {

QueueHandle_t envQueue = nullptr;

void onEspNowReceive(const esp_now_recv_info_t*, const uint8_t* data, int len) {
    if (data == nullptr || len != static_cast<int>(sizeof(EnvReading))) {
        return;
    }

    EnvReading reading{};
    std::memcpy(&reading, data, sizeof(reading));
    const bool validTemperature = reading.temperatureC >= -40.0f && reading.temperatureC <= 80.0f;
    const bool validHumidity = reading.humidityPercent >= 0.0f && reading.humidityPercent <= 100.0f;
    if (validTemperature && validHumidity) {
        xQueueOverwrite(envQueue, &reading);
    }
}

} // namespace

bool beginDoorEspNow() {
    if (envQueue != nullptr) {
        return true;
    }

    envQueue = xQueueCreate(1, sizeof(EnvReading));
    if (envQueue == nullptr) {
        return false;
    }

    if (esp_now_init() == ESP_OK) {
        if (esp_now_register_recv_cb(onEspNowReceive) == ESP_OK) {
            return true;
        }
        esp_now_deinit();
    }

    vQueueDelete(envQueue);
    envQueue = nullptr;
    return false;
}

bool readDoorEspNow(EnvReading& reading) {
    return envQueue != nullptr && xQueueReceive(envQueue, &reading, 0) == pdTRUE;
}
