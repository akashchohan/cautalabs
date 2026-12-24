// Cauta's ear: a reSpeaker Flex XVF3800 (linear) with a XIAO ESP32S3, as a Bluetooth microphone for the Cauta app.
//
//   XVF3800 (four microphones, takes out echo and noise) --I2S--> XIAO --Bluetooth LE--> iPhone --> Cauta on the Pi
//
// It sends sound only while the app asks for it, and only to a phone that was paired with the six digits this program
// writes to the USB line. The XIAO's orange light is on while it listens. Hold BOOT for 3 seconds: forget every phone.
// A button between D0 and GND, if there is one: press to talk.
#include <BLE.h>
#include <Wire.h>
#include <driver/i2s_std.h>
#include "sound.h"

// Seeed's wiki and the board's own test program, read on 2026-12-23. The array gives the clocks.
constexpr gpio_num_t BIT_CLOCK = GPIO_NUM_8, WORD_CLOCK = GPIO_NUM_7, FROM_ARRAY = GPIO_NUM_43;
constexpr int DATA = 5, CLOCK = 6, ARRAY = 0x2C, LAMP = 21, BUTTON = 1, BOOT_KEY = 0;

static const BLEUUID SERVICE("c4a7a000-6561-7220-8000-436175746121"); // the app looks for these
static const BLEUUID SOUND("c4a7a001-6561-7220-8000-436175746121");
static const BLEUUID STATE("c4a7a002-6561-7220-8000-436175746121");
static const BLEUUID ORDERS("c4a7a003-6561-7220-8000-436175746121");

BLEServer server;
BLECharacteristic sound, state, orders;
i2s_chan_handle_t line = nullptr;
volatile uint16_t phone = 0xFFFF; // the paired phone's connection
volatile bool listening = false, saves = false, wantsNews = false; // saves: Cauta waits only for its name
volatile int channel = -1, gain = 0; // -1: the side of the stereo line that has a voice in it
volatile int peak = 0, side = 1, clockRate = 0, angle = -1, speech = 0;
volatile uint32_t cable = 0; // until when the Mac on the USB cable wants the sound. 0: it does not
volatile uint32_t sent = 0, dropped = 0, presses = 0;
char version[16] = "";
QueueHandle_t ready; // finished packets on their way out

constexpr int TRY = RATE * 3; // a test recording of 3 seconds over USB
int16_t *kept = nullptr;
volatile int keptSize = TRY;

// ---- The array ----

bool onCable() { return cable && int32_t(cable - millis()) > 0; }
bool awake() { return listening || onCable(); }
void lamp() { digitalWrite(LAMP, awake() ? LOW : HIGH); } // everybody can see that it listens

// Over the cable the sound goes as it is: two marks, 320 numbers, and a check (mac/ear.py reads it)
void overCable(const int16_t *in) {
  static uint8_t out[2 + FRAME * 2 + 1] = {0xF5, 0xAF};
  memcpy(out + 2, in, FRAME * 2);
  uint8_t check = 0;
  for (int i = 0; i < FRAME * 2; i++) check += out[2 + i];
  out[sizeof out - 1] = check;
  if (Serial.availableForWrite() >= int(sizeof out)) Serial.write(out, sizeof out); // nobody reads: lose it, never wait
}

bool askArray(uint8_t what, uint8_t which, uint8_t *answer, uint8_t size) { // control over I2C: part, order with 0x80 for reading, length
  for (int tries = 0; tries < 4; tries++) {
    Wire.beginTransmission(ARRAY);
    const uint8_t wish[3] = {what, uint8_t(which | 0x80), uint8_t(size + 1)};
    Wire.write(wish, 3);
    if (Wire.endTransmission() || Wire.requestFrom(ARRAY, size + 1) != size + 1) return false;
    const int status = Wire.read();
    for (int i = 0; i < size; i++) answer[i] = Wire.read();
    if (status == 0) return true;
    if (status != 64) return false; // 64: ask again
    delay(2);
  }
  return false;
}

bool tellArray(uint8_t what, uint8_t which, uint8_t value) {
  Wire.beginTransmission(ARRAY);
  const uint8_t wish[4] = {what, which, 1, value};
  Wire.write(wish, 4);
  return Wire.endTransmission() == 0;
}

bool openLine() {
  i2s_chan_config_t plan = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_AUTO, I2S_ROLE_SLAVE);
  plan.dma_desc_num = 6; plan.dma_frame_num = 240;
  if (i2s_new_channel(&plan, nullptr, &line) != ESP_OK) return false;
  i2s_std_config_t how = {
    .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(48000), // only the most it must keep up with; the real clock comes from the array
    .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_STEREO),
    .gpio_cfg = {.mclk = I2S_GPIO_UNUSED, .bclk = BIT_CLOCK, .ws = WORD_CLOCK, .dout = I2S_GPIO_UNUSED, .din = FROM_ARRAY, .invert_flags = {}},
  };
  return i2s_channel_init_std_mode(line, &how) == ESP_OK && i2s_channel_enable(line) == ESP_OK;
}

int measureClock() { // seen on one board, 48,000 with a program called 16k. So it is counted, not believed
  static int32_t wave[480];
  size_t got = 0;
  for (uint32_t began = millis(); millis() - began < 60;) i2s_channel_read(line, wave, sizeof wave, &got, 50);
  uint32_t frames = 0, began = micros();
  while (micros() - began < 300000) {
    if (i2s_channel_read(line, wave, sizeof wave, &got, 100) != ESP_OK) return 0;
    frames += got / 8;
  }
  return frames * 1000000.0 / (micros() - began);
}

void hearing(void *) { // on a core of its own
  static int32_t wave[480];
  static int16_t frame[2][FRAME];
  Thinner thin[2];
  Packer packer;
  static Saver saver;
  int every = 0, filled = 0, loudest[2] = {};
  float level[2] = {};
  for (uint32_t missed = 0;;) {
    if (!every) {
      const int rate = measureClock();
      clockRate = rate; wantsNews = true;
      if (rate < 14000) { delay(1000); continue; } // no clock: the array has no power, or its USB program
      every = max(1, (rate + RATE / 2) / RATE);
      thin[0].begin(every); thin[1].begin(every); filled = 0; missed = 0;
    }
    size_t got = 0;
    if (i2s_channel_read(line, wave, sizeof wave, &got, 200) != ESP_OK) { if (++missed > 5) every = 0; continue; }
    for (size_t i = 0; i + 1 < got / 4; i += 2) {
      int32_t out[2];
      const bool left = thin[0].add(wave[i], out[0]), right = thin[1].add(wave[i + 1], out[1]);
      if (!left || !right) continue;
      for (int s = 0; s < 2; s++) {
        frame[s][filled] = louder(out[s], gain);
        loudest[s] = max(loudest[s], abs(frame[s][filled]));
      }
      if (++filled < FRAME) continue;
      filled = 0;
      for (int s = 0; s < 2; s++) level[s] = level[s] * .98f + loudest[s] * .02f;
      if (channel >= 0) side = channel;
      else if (level[!side] > level[side] * 4 && level[!side] > 40) side = !side; // only when the other one is clearly the voice
      peak = max(int(peak), loudest[side]);
      if (keptSize < TRY) { memcpy(kept + keptSize, frame[side], sizeof frame[side]); keptSize = keptSize + FRAME; }
      const int loud = loudest[side];
      loudest[0] = loudest[1] = 0;
      if (onCable()) overCable(frame[side]);
      if (!listening) continue;
      uint8_t packet[PACKET];
      packer.pack(frame[side], packet);
      saver.add(packet, loud, saves, [](const uint8_t *one) { if (xQueueSend(ready, one, 0) != pdTRUE) dropped = dropped + 1; }); // the air is slower than the voice: lose the newest 20 ms
    }
  }
}

// ---- The phone ----

void sending(void *) {
  uint8_t packet[PACKET];
  for (;;) {
    if (xQueueReceive(ready, packet, portMAX_DELAY) != pdTRUE || !listening || phone == 0xFFFF) continue;
    int tries = 0;
    while (!sound.notify(phone, packet, PACKET) && ++tries < 10 && listening) delay(4); // the radio is full for a moment
    if (tries < 10) sent = sent + 1; else dropped = dropped + 1;
  }
}

String news() { // short words, so that it fits into one packet
  char words[200];
  const int signal = phone == 0xFFFF ? 0 : server.getConnInfo(phone).getRSSI(); // -50 is strong, -90 is about to break
  snprintf(words, sizeof words, "v=1 array=%s rate=%d side=%d peak=%d angle=%d speech=%d on=%d rests=%d gain=%d lost=%lu press=%lu signal=%d",
           *version ? version : "-", clockRate, side, peak, angle, speech, listening, saves, gain, (unsigned long)dropped, (unsigned long)presses, signal);
  return words;
}

void listen(bool on) {
  if (on == listening) return;
  xQueueReset(ready);
  dropped = sent = 0;
  listening = on; wantsNews = true;
  lamp();
  const BLEConnParams quick = {12, 24, 0, 600}, calm = {80, 160, 2, 600}; // 15 to 30 ms; else 100 to 200 ms, which saves battery
  if (phone != 0xFFFF) server.updateConnParams(phone, on ? quick : calm);
}

void obey(const uint8_t *order, size_t size) {
  if (!size) return;
  const int value = size > 1 ? order[1] : 0;
  switch (order[0]) {
    case 'S': listen(true); break;
    case 'X': listen(false); break;
    case 'W': saves = value == '1'; break;
    case 'C': channel = value == 'l' ? 0 : value == 'r' ? 1 : -1; break; // left, right, or by itself
    case 'G': gain = constrain(value - '0', 0, 5); break;
    case 'R': if (kept && keptSize >= TRY) keptSize = 0; break; // loop() sends it when it is full
    case 'L': tellArray(20, 12, constrain(value - '0', 0, 5)); break; // the lights of the array, if it has some
  }
  wantsNews = true;
}

void openAir() {
  BLE.begin("Cauta Ear");
  BLE.setPower(9); // the most it can: 9 dBm
  BLE.setMTU(247);
  BLESecurity safe = BLE.getSecurity();
  safe.setIOCapability(BLEIOCapability::DisplayOnly);
  safe.setAuthenticationMode(true, true, true); // remembered, with a code, and with the newer kind of keys
  safe.setRandomPassKey();
  safe.regenPassKeyOnConnect(true);
  safe.onPassKeyDisplay([](const BLEConnInfo &, uint32_t code) { Serial.printf("\nType this on your iPhone: %06lu\n", (unsigned long)code); });
  safe.onAuthenticationComplete([](const BLEConnInfo &who, bool fine) {
    Serial.println(fine ? "Paired" : "Pairing failed");
    if (fine) { phone = who.getHandle(); wantsNews = true; }
  });
  server = BLE.createServer();
  server.onConnect([](BLEServer s, const BLEConnInfo &who) {
    // The usual speed, not the double one: that saves battery, but reaches less far
    s.setDataLen(who.getHandle(), 251, 2120);
  });
  server.onDisconnect([](BLEServer, const BLEConnInfo &who, uint8_t why) {
    Serial.printf("\nDropped: reason 0x%02x\n", why); // 0x08: the radio lost it. 0x13: the phone hung up
    if (who.getHandle() == phone) { listen(false); phone = 0xFFFF; }
    BLE.startAdvertising();
  });
  BLEService service = server.createService(SERVICE);
  sound = service.createCharacteristic(SOUND, BLEProperty::Read | BLEProperty::Notify, BLEPermission::ReadAuthenticated);
  state = service.createCharacteristic(STATE, BLEProperty::Read | BLEProperty::Notify, BLEPermission::ReadAuthenticated);
  orders = service.createCharacteristic(ORDERS, BLEProperty::Write | BLEProperty::WriteNR, BLEPermission::WriteAuthenticated);
  state.onRead([](BLECharacteristic &me, const BLEConnInfo &who) { phone = who.getHandle(); me.setValue(news()); }); // only a paired phone gets here
  orders.onWrite([](BLECharacteristic &me, const BLEConnInfo &who) {
    phone = who.getHandle();
    size_t size = 0;
    const uint8_t *order = me.getValue(&size);
    obey(order, size);
  });
  server.start();
  BLEAdvertising sign = BLE.getAdvertising();
  sign.addServiceUUID(SERVICE);
  sign.setInterval(150, 250);
  sign.start();
}

// ---- Everything together ----

void setup() {
  Serial.setTxBufferSize(8192); // 0.2 seconds of sound for the cable
  Serial.begin(115200);
  Serial.setTxTimeoutMs(5); // on a power bank nobody reads this
  kept = (int16_t *)ps_malloc(TRY * 2);
  pinMode(LAMP, OUTPUT); digitalWrite(LAMP, HIGH);
  pinMode(BUTTON, INPUT_PULLUP); pinMode(BOOT_KEY, INPUT_PULLUP);
  setCpuFrequencyMhz(160);
  Wire.begin(DATA, CLOCK, 100000);
  ready = xQueueCreate(32, PACKET); // two thirds of a second
  const bool fine = openLine();
  openAir();
  if (!fine) Serial.println("The sound line did not open");
  else xTaskCreatePinnedToCore(hearing, "hearing", 6144, nullptr, 10, nullptr, 1);
  xTaskCreatePinnedToCore(sending, "sending", 6144, nullptr, 9, nullptr, 0);
}

void sendTry() {
  Serial.setTxTimeoutMs(500);
  Serial.printf("\nWAVE %d\n", TRY * 2);
  for (int at = 0; at < TRY * 2;) {
    const size_t gone = Serial.write((const uint8_t *)kept + at, min(1024, TRY * 2 - at));
    if (!gone) break;
    at += gone;
  }
  Serial.setTxTimeoutMs(5);
}

void loop() {
  static int before = TRY;
  if (keptSize >= TRY && before < TRY) sendTry();
  before = keptSize;
  static uint32_t told = 0, asked = 0, heldSince = 0;
  static bool was = false;
  const uint32_t now = millis();

  if (now - asked > (awake() ? 250 : 2000)) {
    asked = now;
    uint8_t is[4];
    if (!*version && askArray(48, 0, is, 3)) snprintf(version, sizeof version, "%d.%d.%d", is[0], is[1], is[2]);
    if (askArray(20, 18, is, 4)) { angle = is[0] | is[1] << 8; speech = is[2] | is[3] << 8; }
  }

  const bool down = digitalRead(BUTTON) == LOW;
  if (down && !was) { presses = presses + 1; wantsNews = true; }
  was = down;

  if (digitalRead(BOOT_KEY) == HIGH) heldSince = 0;
  else if (!heldSince) heldSince = now | 1;
  else if (now - heldSince > 3000) { heldSince = 0; BLE.getSecurity().deleteAllBonds(); Serial.println("Forgot every phone"); delay(500); ESP.restart(); }

  if (wantsNews || now - told > (awake() ? 1000 : 5000)) {
    told = now; wantsNews = false;
    const String words = news();
    peak = 0;
    Serial.println(words);
    if (phone != 0xFFFF && state.getSubscribedCount()) state.notify(phone, (const uint8_t *)words.c_str(), words.length());
  }
  if (cable && !onCable()) { cable = 0; lamp(); }
  // Only over USB: U sends the sound down the cable for 5 seconds. The same orders over USB, to try the board without a phone: S, X, Cl, Cr, Ca, G3, L0; R records 3 seconds (try_board.py)
  if (Serial.available()) { const String typed = Serial.readStringUntil('\n'); if (typed == "U") { cable = (now + 5000) | 1; lamp(); } else obey((const uint8_t *)typed.c_str(), typed.length()); }
  delay(20);
}
