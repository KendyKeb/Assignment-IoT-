#include "EnvEspNow.h"
#include "../../../Shared/network_config.h"

#include <Arduino.h>
#include <WiFi.h>
#include <cstring>
#include <esp_now.h>
#include <esp_wifi.h>

bool beginEnvEspNow() {
    if (!WiFi.mode(WIFI_STA)) {
        Serial.println("[ENV] Cannot start Wi-Fi radio");
        return false;
    }
    WiFi.setAutoReconnect(false);
    WiFi.setSleep(false);
    const esp_err_t channelResult = esp_wifi_set_channel(espNowChannel, WIFI_SECOND_CHAN_NONE);
    if (channelResult != ESP_OK) {
        Serial.printf("[ENV] Cannot set ESP-NOW channel: %s\n", esp_err_to_name(channelResult));
        return false;
    }

    const esp_err_t initResult = esp_now_init();
    if (initResult != ESP_OK) {
        Serial.printf("[ENV] ESP-NOW init failed: %s\n", esp_err_to_name(initResult));
        return false;
    }

    esp_now_peer_info_t peer{};
    std::memcpy(peer.peer_addr, doorMac, sizeof(doorMac));
    peer.channel = espNowChannel;
    peer.ifidx = WIFI_IF_STA;
    const esp_err_t peerResult = esp_now_add_peer(&peer);
    if (peerResult != ESP_OK) {
        Serial.printf("[ENV] ESP-NOW peer setup failed: %s\n", esp_err_to_name(peerResult));
        esp_now_deinit();
        return false;
    }

    Serial.printf("[ENV] ESP-NOW ready on channel %u\n", static_cast<unsigned>(WiFi.channel()));
    return true;
}

void sendEnvReading(const EnvReading& reading) {
    const auto* data = reinterpret_cast<const uint8_t*>(&reading);
    const esp_err_t result = esp_now_send(doorMac, data, sizeof(reading));
    if (result != ESP_OK) {
        Serial.printf("[ENV] ESP-NOW send failed: %s\n", esp_err_to_name(result));
    }
}
