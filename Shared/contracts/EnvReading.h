#pragma once

// ESP-NOW payload from Node_ENV to Node_DOOR; both sides must keep this exact layout.
struct EnvReading {
    float temperatureC;
    float humidityPercent;
};
