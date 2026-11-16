
#include <Arduino.h>

// Cam bien Sharp GP2Y0A02YK0F
const int sensorPin = 1;

// Bang dien ap tham khao (V)
const float voltageTable[] = {
  2.55, 2.00, 1.55, 1.25, 1.05,
  0.82, 0.68, 0.52, 0.45
};

// Bang khoang cach (cm)
const float distanceTable[] = {
  20, 30, 40, 50, 60,
  80, 100, 130, 150
};

const int N = 9;

// Chuyen dien ap sang khoang cach
float readDistance(float voltage) {
  if (voltage > voltageTable[0] ||
      voltage < voltageTable[N - 1]) {
    return -1;
  }

  for (int i = 0; i < N - 1; i++) {
    if (voltage <= voltageTable[i] &&
        voltage >= voltageTable[i + 1]) {

      float ratio =
          (voltage - voltageTable[i]) /
          (voltageTable[i + 1] - voltageTable[i]);

      return distanceTable[i] +
             ratio * (distanceTable[i + 1] -
                      distanceTable[i]);
    }
  }

  return -1;
}

void setup() {
  Serial.begin(9600);

  pinMode(sensorPin, INPUT);

  // ESP32-S3 ADC 12-bit
  analogReadResolution(12);

  // Tang dai do dien ap ADC
  analogSetPinAttenuation(sensorPin, ADC_11db);

  Serial.println("GP2Y0A02YK0F Started");
}

void loop() {
  uint32_t sumADC = 0;
  uint32_t sumMV = 0;

  // Lay trung binh 10 mau
  for (int i = 0; i < 10; i++) {
    sumADC += analogRead(sensorPin);
    sumMV += analogReadMilliVolts(sensorPin);
    delay(5);
  }

  float adc = sumADC / 10.0f;
  float voltage = sumMV / 10000.0f;

  float distance = readDistance(voltage);

  Serial.print("ADC: ");
  Serial.print(adc, 0);

  Serial.print(" | Voltage: ");
  Serial.print(voltage, 3);
  Serial.print(" V");

  Serial.print(" | Distance: ");

  if (distance < 0) {
    Serial.println("Ngoai dai do");
  } else {
    Serial.print(distance, 1);
    Serial.println(" cm");
  }

  delay(150);
}
