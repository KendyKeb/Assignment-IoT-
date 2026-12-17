# Hardware

Both boards are YoloUNO (ESP32-S3) and are powered over USB-C. The pin numbers below are ESP32-S3 GPIO numbers as written in the firmware.

![Node_ENV with the DHT20 (top) and Node_DOOR with the Sharp GP2Y0A02YK0F (bottom), each connected through a Grove cable](images/hardware.png)

## Node_DOOR (YoloUNO #2)

| Sensor / part | Pin | Firmware constant |
| --- | --- | --- |
| Sharp GP2Y0A02YK0F, VCC | 5 V | — |
| Sharp GP2Y0A02YK0F, GND | GND | — |
| Sharp GP2Y0A02YK0F, Vo | GPIO1 (ADC1) | `distanceSensorPin` in `Node_DOOR/src/main.cpp` |
| NeoPixel RGB LED | GPIO45, on the board | `neoPixelPin` in `Node_DOOR/src/actuators/DoorLed.cpp` |

The sensor needs 4.5–5.5 V, so it must take the 5 V pin, not 3.3 V. Its output stays below about 2.8 V across the 20–150 cm range, which the ESP32-S3 ADC reads directly with `analogReadMilliVolts()`. GPIO1 belongs to ADC1, which keeps working while Wi-Fi is on.

The sensor draws current in short bursts each time it measures. A 10 µF electrolytic and a 100 nF ceramic capacitor between VCC and GND, close to the sensor, reduce the spikes this puts on the output. The firmware filter handles what remains (see [architecture.md](architecture.md#distance-filtering)).

Readings below 20 cm are not valid: inside that distance the output voltage falls again and looks like a far object. Mount the sensor so a person cannot stand closer than 20 cm, for example on the wall beside the door frame.

## Node_ENV (YoloUNO #1)

| Sensor | Pin | Firmware constant |
| --- | --- | --- |
| DHT20 VCC | 3.3 V | — |
| DHT20 GND | GND | — |
| DHT20 SDA | GPIO11 | `i2cSdaPin` in `Node_ENV/src/sensors/Dht20Sensor.cpp` |
| DHT20 SCL | GPIO12 | `i2cSclPin` in `Node_ENV/src/sensors/Dht20Sensor.cpp` |

The DHT20 answers at I2C address `0x38`. If `Node_ENV` prints `Sensor initialization failed`, check SDA and SCL are not swapped.

## Laptop

Any USB or built-in webcam works. `ai.camera_index` in `Gateway/config/config.local.json` selects it (0 is the first camera). Close other apps that hold the camera, or the AI worker reports `camera_unavailable`.

## References

- Sharp GP2Y0A02YK0F datasheet: <https://global.sharp/products/device/lineup/data/pdf/datasheet/gp2y0a02yk_e.pdf>
- ESP32-S3 ADC in Arduino: <https://docs.espressif.com/projects/arduino-esp32/en/latest/api/adc.html>
- DHT20 library: <https://github.com/RobTillaart/DHT20>
- YoloUNO pinout: <https://ohstem.vn/wp-content/uploads/2023/12/pinout-mach-yolo-uno.png>
