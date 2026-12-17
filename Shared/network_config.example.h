#pragma once

// Copy this file to Shared/network_config.h (gitignored), fill in your network, then build
// Node_DOOR and Node_ENV. Changing boards needs no code edits.

#include <stdint.h>

constexpr char wifiSsid[] = "YOUR_2_4GHZ_SSID";
constexpr char wifiPassword[] = "YOUR_WIFI_PASSWORD";
// Channel of the access point above. DOOR joins only that channel; ENV transmits on it.
constexpr uint8_t espNowChannel = 1;

// Laptop running Mosquitto: IPv4 from `ipconfig`, account from Gateway/config/config.local.json.
constexpr char mqttHost[] = "192.168.1.10";
constexpr uint16_t mqttPort = 1883;
constexpr char mqttUser[] = "iot_group";
constexpr char mqttPassword[] = "YOUR_MQTT_PASSWORD";

// Wi-Fi STA MAC printed by Node_DOOR at boot ("Wi-Fi STA MAC: ..."); ENV sends ESP-NOW here.
constexpr uint8_t doorMac[6] = {0xA4, 0xCB, 0x8F, 0xE5, 0xE7, 0xD4};
