// The chips of the Waveshare ESP32-S3-Touch-AMOLED-1.75, without other libraries. Pins and orders were read on 2026-12-24 in
// Waveshare's repository (pin_config.h, docs/HARDWARE_REFERENCE.md, examples), Arduino_GFX (CO5300), SensorLib (CST9217,
// PCF85063), XPowersLib (AXP2101) and esp-bsp (ES8311, ES7210). README.md has the addresses.
#pragma once
#include <Arduino.h>
#include <Wire.h>
#include <driver/i2s_std.h>
#include <driver/spi_master.h>
#include <esp_heap_caps.h>
#include <esp_lcd_panel_io.h>
#include "paint.h"
#include "link.h"

constexpr int BUS_DATA = 15, BUS_CLOCK = 14, SCREEN_RESET = 39, TOUCH_RESET = 40, TOUCH_SAYS = 11, AMPLIFIER = 46, KEY = 0;
constexpr int CARD_CLOCK = 2, CARD_ORDER = 1, CARD_DATA = 3, CARD_SELECT = 41;
constexpr uint8_t TOUCH = 0x5A, POWER = 0x34, CLOCK_CHIP = 0x51, SPEAKER = 0x18, MICROPHONES = 0x40;

// ---- The bus that everything but the picture and the sound goes over. Only loop() uses it. ----
inline bool put(uint8_t who, uint8_t where, uint8_t what) { Wire.beginTransmission(who); Wire.write(where); Wire.write(what); return Wire.endTransmission() == 0; }
inline int get(uint8_t who, uint8_t where) { Wire.beginTransmission(who); Wire.write(where); return Wire.endTransmission() || Wire.requestFrom(int(who), 1) != 1 ? -1 : Wire.read(); }
inline bool change(uint8_t who, uint8_t where, uint8_t keep, uint8_t set) { const int now = get(who, where); return now >= 0 && put(who, where, (now & keep) | set); }

// ---- The picture: CO5300, four wires at once ----
class Screen {
  static constexpr int ROWS = 20; // sent at a time
  esp_lcd_panel_io_handle_t line = nullptr;
  uint16_t *strips[2] = {};
  SemaphoreHandle_t free_ = nullptr;
  int shines = -1;
  bool lit = true;
  static bool sent(esp_lcd_panel_io_handle_t, esp_lcd_panel_io_event_data_t *, void *me) { BaseType_t woke = pdFALSE; xSemaphoreGiveFromISR(((Screen *)me)->free_, &woke); return woke == pdTRUE; }
  void order(uint8_t what, std::initializer_list<uint8_t> with = {}) { esp_lcd_panel_io_tx_param(line, 0x02 << 24 | what << 8, with.size() ? with.begin() : nullptr, with.size()); }

public:
  bool begin() {
    pinMode(SCREEN_RESET, OUTPUT);
    digitalWrite(SCREEN_RESET, HIGH); delay(10); digitalWrite(SCREEN_RESET, LOW); delay(200); digitalWrite(SCREEN_RESET, HIGH); delay(200);
    free_ = xSemaphoreCreateCounting(2, 2);
    for (auto &strip : strips) if (!(strip = (uint16_t *)heap_caps_malloc(SIDE * ROWS * 2, MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL))) return false;
    spi_bus_config_t bus = {};
    bus.sclk_io_num = 38; bus.data0_io_num = 4; bus.data1_io_num = 5; bus.data2_io_num = 6; bus.data3_io_num = 7;
    bus.data4_io_num = bus.data5_io_num = bus.data6_io_num = bus.data7_io_num = -1;
    bus.max_transfer_sz = SIDE * ROWS * 2 + 8; bus.flags = SPICOMMON_BUSFLAG_QUAD;
    if (spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO) != ESP_OK) return false;
    esp_lcd_panel_io_spi_config_t how = {};
    how.cs_gpio_num = GPIO_NUM_12; how.dc_gpio_num = GPIO_NUM_NC; how.spi_mode = 0; how.pclk_hz = 40 * 1000 * 1000; how.trans_queue_depth = 4;
    how.on_color_trans_done = sent; how.user_ctx = this; how.lcd_cmd_bits = 32; how.lcd_param_bits = 8; how.flags.quad_mode = true;
    if (esp_lcd_new_panel_io_spi((esp_lcd_spi_bus_handle_t)SPI2_HOST, &how, &line) != ESP_OK) return false;
    order(0x11); delay(120);
    order(0xFE, {0x00}); order(0xC4, {0x80}); order(0x3A, {0x55}); order(0x53, {0x20}); order(0x63, {0xFF});
    order(0x51, {0x00}); order(0x58, {0x00}); order(0x20); order(0x36, {0x00}); order(0x29); delay(10);
    return true;
  }
  void show(const uint16_t *points) {
    for (int y = 0, n = 0; y < SIDE; y += ROWS, n ^= 1) {
      const int rows = min(ROWS, SIDE - y);
      if (xSemaphoreTake(free_, pdMS_TO_TICKS(200)) != pdTRUE) return;
      const uint32_t *in = (const uint32_t *)(points + y * SIDE);
      uint32_t *out = (uint32_t *)strips[n];
      for (int i = 0; i < SIDE * rows / 2; i++) { const uint32_t two = in[i]; out[i] = (two >> 8 & 0x00FF00FF) | (two << 8 & 0xFF00FF00); }
      const int x0 = 6, x1 = 6 + SIDE - 1, y1 = y + rows - 1; // the glass begins at the seventh column of the chip
      order(0x2A, {uint8_t(x0 >> 8), uint8_t(x0), uint8_t(x1 >> 8), uint8_t(x1)});
      order(0x2B, {uint8_t(y >> 8), uint8_t(y), uint8_t(y1 >> 8), uint8_t(y1)});
      esp_lcd_panel_io_tx_color(line, 0x32 << 24 | 0x2C << 8, strips[n], SIDE * rows * 2);
    }
  }
  void light(int much) {
    if (much == shines) return;
    shines = much;
    if (!much && lit) order(0x28);
    if (much && !lit) order(0x29);
    lit = much;
    order(0x51, {uint8_t(much)});
  }
};

// ---- The finger: CST9217 ----
class Glass {
  static bool ask(uint8_t a, uint8_t b, uint8_t *answer, int size) {
    Wire.beginTransmission(TOUCH); Wire.write(a); Wire.write(b);
    if (Wire.endTransmission() || Wire.requestFrom(int(TOUCH), size) != size) return false;
    for (int i = 0; i < size; i++) answer[i] = Wire.read();
    return true;
  }

public:
  int chip = 0;
  void reset() { digitalWrite(TOUCH_RESET, LOW); delay(10); digitalWrite(TOUCH_RESET, HIGH); delay(40); }
  bool begin() {
    pinMode(TOUCH_RESET, OUTPUT); pinMode(TOUCH_SAYS, INPUT_PULLUP);
    for (int tries = 0; tries < 3 && !chip; tries++) {
      reset();
      Wire.beginTransmission(TOUCH); Wire.write(0xD1); Wire.write(0x01); Wire.endTransmission(); delay(10);
      uint8_t is[4];
      if (ask(0xD2, 0x04, is, 4)) chip = is[2] | is[3] << 8;
      if (chip != 0x9217 && chip != 0x9220) chip = 0;
    }
    reset(); // back to its usual work
    return chip;
  }
  bool read(float &x, float &y) { // is a finger on it?
    uint8_t in[15];
    if (!ask(0xD0, 0x00, in, sizeof in)) return false;
    Wire.beginTransmission(TOUCH); Wire.write(0xD0); Wire.write(0x00); Wire.write(0xAB); Wire.endTransmission(); // seen
    if (in[0] == 0xAB || !in[0] || in[6] != 0xAB) return false;
    const int fingers = in[5] & 0x7F;
    if (!fingers || fingers > 2 || (in[0] & 15) != 6) return false;
    x = constrain(465 - (in[1] << 4 | in[3] >> 4), 0, 465); y = constrain(465 - (in[2] << 4 | (in[3] & 15)), 0, 465);
    return true;
  }
};

// ---- Battery and charging: AXP2101. The rails for the other chips are on by themselves and are never touched here. ----
class Battery {
public:
  bool there = false;
  bool begin() {
    there = get(POWER, 0x03) == 0x4A;
    if (!there) return false;
    change(POWER, 0x50, 0xF0, 0x10); change(POWER, 0x30, ~0x02, 0x01); // no heat sensor in this battery; measure its voltage
    change(POWER, 0x68, 0xFF, 0x01);                                   // look whether there is one
    change(POWER, 0x61, 0xF0, 2); change(POWER, 0x62, 0xE0, 10); change(POWER, 0x63, 0xF0, 1); change(POWER, 0x64, 0xF8, 3); // 50, 400 and 25 mA, and never more than 4.2 V
    put(POWER, 0x49, 0xFF);
    change(POWER, 0x41, 0xFF, 0x08); // it notes a short press of the PWR key
    return true;
  }
  int percent() { return there && (get(POWER, 0x00) & 0x08) ? min(100, get(POWER, 0xA4)) : -1; }
  bool charging() { return there && get(POWER, 0x01) >> 5 == 1; }
  bool cable() { return !there || (get(POWER, 0x00) & 0x20); }
  bool pressed() {
    if (!there || !(get(POWER, 0x49) & 0x08)) return false;
    put(POWER, 0x49, 0x08);
    return true;
  }
};

// ---- The clock that goes on without power: PCF85063 ----
inline int64_t clockRead() {
  uint8_t b[7];
  Wire.beginTransmission(CLOCK_CHIP); Wire.write(0x04);
  if (Wire.endTransmission() || Wire.requestFrom(int(CLOCK_CHIP), 7) != 7) return 0;
  for (auto &one : b) one = Wire.read();
  if (b[0] & 0x80) return 0; // it had stopped
  auto dec = [](uint8_t v) { return (v >> 4) * 10 + (v & 15); };
  struct tm t = {};
  t.tm_sec = dec(b[0] & 0x7F); t.tm_min = dec(b[1] & 0x7F); t.tm_hour = dec(b[2] & 0x3F); t.tm_mday = dec(b[3] & 0x3F); t.tm_mon = dec(b[5] & 0x1F) - 1; t.tm_year = 100 + dec(b[6]);
  return mktime(&t); // the board has no time zone: this is UTC
}
inline void clockWrite(int64_t utc) {
  const time_t at = utc; struct tm t; gmtime_r(&at, &t);
  auto bcd = [](int v) { return uint8_t(v / 10 << 4 | v % 10); };
  change(CLOCK_CHIP, 0x00, ~0x22, 0); // it runs, with 24 hours
  Wire.beginTransmission(CLOCK_CHIP); Wire.write(0x04);
  for (int v : {t.tm_sec, t.tm_min, t.tm_hour, t.tm_mday, t.tm_wday, t.tm_mon + 1, t.tm_year % 100}) Wire.write(bcd(v));
  Wire.endTransmission();
}

// ---- Two microphones (ES7210) and the loudspeaker plug (ES8311), 16,000 values a second ----
class Sound {
public:
  i2s_chan_handle_t out = nullptr, in = nullptr;
  bool ears = false, mouth = false;
  bool begin() {
    pinMode(AMPLIFIER, OUTPUT); digitalWrite(AMPLIFIER, LOW);
    i2s_chan_config_t plan = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_AUTO, I2S_ROLE_MASTER);
    plan.dma_desc_num = 6; plan.dma_frame_num = FRAME; plan.auto_clear = true;
    if (i2s_new_channel(&plan, &out, &in) != ESP_OK) return false;
    i2s_std_config_t how = {
      .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(RATE), // with 256 beats a value for the chips
      .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_STEREO),
      .gpio_cfg = {.mclk = GPIO_NUM_42, .bclk = GPIO_NUM_9, .ws = GPIO_NUM_45, .dout = GPIO_NUM_8, .din = GPIO_NUM_10, .invert_flags = {}},
    };
    if (i2s_channel_init_std_mode(out, &how) != ESP_OK || i2s_channel_init_std_mode(in, &how) != ESP_OK) return false;
    i2s_channel_enable(out); i2s_channel_enable(in);
    delay(20);
    ears = get(MICROPHONES, 0x3D) == 0x72;
    if (ears) {
      const uint8_t orders[][2] = {{0x00, 0xFF}, {0x00, 0x32}, {0x09, 0x30}, {0x0A, 0x30}, {0x23, 0x2A}, {0x22, 0x0A}, {0x21, 0x2A}, {0x20, 0x0A}, {0x11, 0x60}, {0x12, 0x00},
        {0x40, 0xC3}, {0x41, 0x70}, {0x42, 0x70}, {0x43, 0x1A}, {0x44, 0x1A}, {0x45, 0x10}, {0x46, 0x10}, {0x47, 0x08}, {0x48, 0x08}, {0x49, 0x08}, {0x4A, 0x08}, // both microphones 30 dB louder
        {0x07, 0x20}, {0x02, 0xC1}, {0x04, 0x01}, {0x05, 0x00}, {0x06, 0x04}, {0x4B, 0x0F}, {0x4C, 0x0F}, {0x00, 0x71}, {0x00, 0x41}};
      for (auto &one : orders) ears = put(MICROPHONES, one[0], one[1]) && ears;
    }
    mouth = get(SPEAKER, 0xFD) == 0x83;
    if (mouth) {
      put(SPEAKER, 0x00, 0x1F); delay(20);
      const uint8_t orders[][2] = {{0x00, 0x00}, {0x00, 0x80}, {0x01, 0x3F}, {0x02, 0x00}, {0x03, 0x10}, {0x04, 0x10}, {0x05, 0x00}, {0x06, 0x03}, {0x07, 0x00}, {0x08, 0xFF},
        {0x09, 0x0C}, {0x0A, 0x0C}, {0x0D, 0x01}, {0x0E, 0x02}, {0x12, 0x00}, {0x13, 0x10}, {0x1C, 0x6A}, {0x37, 0x08}, {0x31, 0x00}};
      for (auto &one : orders) mouth = put(SPEAKER, one[0], one[1]) && mouth;
      volume(60);
    }
    return ears && mouth;
  }
  void volume(int percent) { put(SPEAKER, 0x32, percent ? percent * 256 / 100 - 1 : 0); }
};
