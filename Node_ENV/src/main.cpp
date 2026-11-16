#include <Arduino.h>
#include <Adafruit_NeoPixel.h>

#define NEO_PIN 45
#define LED_COUNT 1 
#define LED_PIN 48

void task_neo_blinky(void *pvParameters){

    Adafruit_NeoPixel strip(LED_COUNT, NEO_PIN, NEO_GRB + NEO_KHZ800);
    strip.begin();

    strip.clear();
    strip.show();

    while(1) {
      // RED
      strip.setPixelColor(0, strip.Color(255, 0, 0)); 
      strip.show();
      vTaskDelay(1000);

      // GREEN
      strip.setPixelColor(0, strip.Color(0, 255, 0));
      strip.show();
      vTaskDelay(2000);

      // BLUE
      strip.setPixelColor(0, strip.Color(0, 0, 255));
      strip.show();
      vTaskDelay(2000);
    }
}

void task_led_blinky(void *pvParameters) {
  pinMode(LED_PIN, OUTPUT); 

  while (1) {
    digitalWrite(LED_PIN, HIGH);
    vTaskDelay(1500);
        
    digitalWrite(LED_PIN, LOW);
    vTaskDelay(500);
  }
}

void setup() {
  // put your setup code here, to run once for task creation
  Serial.begin(115200);
  xTaskCreate(task_led_blinky , "LED Control", 2048, NULL, 2, NULL);
  xTaskCreate(task_neo_blinky, "NEO Control", 2048, NULL, 2, NULL);
}

void loop() {
  // Serial.println("Hello Custom Board");
  // delay(1000);
}
