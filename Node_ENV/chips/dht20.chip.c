#include "wokwi-api.h"
#include <stdint.h>
#include <stdlib.h>

#define DHT20_ADDR 0x38

typedef struct {
  uint32_t temp_attr;
  uint32_t hum_attr;
  uint8_t  frame[7];   
  uint8_t  idx;
} chip_state_t;

static uint8_t crc8(const uint8_t *d, int n) {
  uint8_t crc = 0xFF;
  for (int i = 0; i < n; i++) {
    crc ^= d[i];
    for (int b = 0; b < 8; b++) {
      crc = (crc & 0x80) ? (uint8_t)((crc << 1) ^ 0x31) : (uint8_t)(crc << 1);
    }
  }
  return crc;
}

static void build_frame(chip_state_t *s) {
  float t = attr_read_float(s->temp_attr);
  float h = attr_read_float(s->hum_attr);
  if (h < 0) h = 0;
  if (h > 100) h = 100;
  if (t < -50) t = -50;
  if (t > 150) t = 150;

  uint32_t hr = (uint32_t)(h / 100.0f * 1048576.0f);
  uint32_t tr = (uint32_t)((t + 50.0f) / 200.0f * 1048576.0f);
  if (hr > 1048575u) hr = 1048575u;
  if (tr > 1048575u) tr = 1048575u;

  s->frame[0] = 0x18;                              
  s->frame[1] = (uint8_t)(hr >> 12);
  s->frame[2] = (uint8_t)(hr >> 4);
  s->frame[3] = (uint8_t)(((hr & 0xF) << 4) | ((tr >> 16) & 0xF));
  s->frame[4] = (uint8_t)(tr >> 8);
  s->frame[5] = (uint8_t)tr;
  s->frame[6] = crc8(s->frame, 6);
}

static bool on_i2c_connect(void *user_data, uint32_t address, bool read) {
  chip_state_t *s = (chip_state_t *)user_data;
  if (read) {          
    build_frame(s);
    s->idx = 0;
  }
  return true;         
}

static uint8_t on_i2c_read(void *user_data) {
  chip_state_t *s = (chip_state_t *)user_data;
  uint8_t b = s->frame[s->idx];
  if (s->idx < 6) s->idx++;
  return b;
}

static bool on_i2c_write(void *user_data, uint8_t data) {
  return true;         
}

void chip_init(void) {
  chip_state_t *s = (chip_state_t *)calloc(1, sizeof(chip_state_t));
  s->temp_attr = attr_init_float("temperature", 25.0f);
  s->hum_attr  = attr_init_float("humidity", 50.0f);

  i2c_config_t cfg = {
    .address = DHT20_ADDR,
    .scl = pin_init("SCL", INPUT_PULLUP),
    .sda = pin_init("SDA", INPUT_PULLUP),
    .connect = on_i2c_connect,
    .read = on_i2c_read,
    .write = on_i2c_write,
    .user_data = s,
  };
  i2c_init(&cfg);
}