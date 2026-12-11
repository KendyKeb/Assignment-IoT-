#include "Dht20Sensor.h"

#include <DHT20.h>
#include <Wire.h>

namespace {

constexpr int i2cSdaPin = 11;
constexpr int i2cSclPin = 12;
DHT20 dht20;

} // namespace

bool beginDht20() {
    Wire.begin(i2cSdaPin, i2cSclPin);
    return dht20.begin();
}

bool readDht20(EnvReading& reading) {
    if (dht20.read() != DHT20_OK) {
        return false;
    }
    reading = {dht20.getTemperature(), dht20.getHumidity()};
    return true;
}
