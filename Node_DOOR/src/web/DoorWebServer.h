#pragma once

#include "../sensors/DoorDistance.h"

struct DoorWebState {
    float distanceCm = -1.0f;
    bool monitoringEnabled = true;
    int detectThresholdCm = 50;
    bool hasEnvironmentReading = false;
    float temperatureC = 0.0f;
    float humidityPercent = 0.0f;
};

// Restores the settings last saved from the web page, so a reboot keeps monitoring off.
void loadDoorSettings(DoorWebState& state);
void beginDoorWebServer(DoorWebState& state);
void handleDoorWebServer();
