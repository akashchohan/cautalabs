// Cauta's pendant: a Waveshare ESP32-S3-Touch-AMOLED-1.75 as Cauta's face. It thinks nothing itself.
//
//   by cable:  pendant --USB--> Mac (mac/pendant.py) --> Cauta on the Pi (core/pendant.py)
//   outside:   pendant --Bluetooth LE--> Cauta on the iPhone (phone/Cauta/Pendant.swift) --> the same
//
// The microphones are open only while a finger is on the screen or the BOOT key is down, or while it records to the card.
// Only a phone that was paired with the six digits on its screen can talk to it.
#include <BLE.h>
#include <Preferences.h>
#include <SD_MMC.h>
#include "board.h"
#include "face.h"

SET_LOOP_TASK_STACK_SIZE(16 * 1024);

static const BLEUUID SERVICE("c4a7b000-6561-7220-8000-436175746121"); // the app looks for these
static const BLEUUID SOUND("c4a7b001-6561-7220-8000-436175746121");   // to the phone: packets of 20 ms
static const BLEUUID STATE("c4a7b002-6561-7220-8000-436175746121");   // to the phone: lines of text
static const BLEUUID ORDERS("c4a7b003-6561-7220-8000-436175746121");  // from the phone: lines of text, in any pieces
static const BLEUUID VOICE("c4a7b004-6561-7220-8000-436175746121");   // from the phone: packets of 20 ms

Screen screen; Glass glass; Battery power; Sound sounds; Face face; Ring ring; Canvas canvas{nullptr}; Preferences kept;
BLEServer server;
BLECharacteristic hears, state, orders, voice;
volatile uint16_t phone = 0xFFFF;
volatile uint32_t cableAt = 0, airAt = 0, code = 0; // when Cauta last sent a line this way; the digits to show
volatile bool open_ = false, writes = false;        // the microphones go to Cauta; they go to the card
volatile float level = 0;
volatile uint32_t beep = 0, lost = 0;
QueueHandle_t lines, packets;   // what came in, for loop(); packets on their way to the phone
StreamBufferHandle_t playing, taping; // sound for the loudspeaker; sound for the card
SemaphoreHandle_t cable;        // one writer at a time
String parts;                   // which chips answered
bool touchFine = false;

bool byCable() { return cableAt && millis() - cableAt < 25000; }
bool byAir() { return phone != 0xFFFF && airAt && millis() - airAt < 40000; }

bool toPhone() { return phone != 0xFFFF && !byCable(); } // even when it was silent for a while: iOS lets the app sleep, and this wakes it

void write(const uint8_t *what, size_t size) { // the whole of it or nothing: a computer that does not read must not stop us
  xSemaphoreTake(cable, portMAX_DELAY);
  if (Serial.availableForWrite() >= int(size)) Serial.write(what, size);
  xSemaphoreGive(cable);
}
void tell(const std::string &words) { // to Cauta, on the line it answers on
  const std::string line = "> " + words + "\n";
  if (toPhone()) state.notify(phone, (const uint8_t *)line.data(), line.size());
  else write((const uint8_t *)line.data(), line.size());
}

// ---- Sound, on a core of its own ----
void sounding(void *) {
  static int16_t both[FRAME * 2], frame[FRAME], play[FRAME];
  Packer packer;
  bool loud = false;
  int quiet = 0;
  float turn = 0;
  for (;;) {
    size_t got = 0;
    if (i2s_channel_read(sounds.in, both, sizeof both, &got, 200) != ESP_OK) { delay(20); continue; }
    float sum = 0;
    for (int i = 0; i < FRAME; i++) { frame[i] = (both[2 * i] + both[2 * i + 1]) / 2; sum += float(frame[i]) * frame[i]; }
    if (open_ || writes) level = sqrtf(sum / FRAME) / 32768;
    if (open_) {
      if (toPhone()) { uint8_t packet[PACKET]; packer.pack(frame, packet); if (xQueueSend(packets, packet, 0) != pdTRUE) lost = lost + 1; }
      else { static uint8_t piece[PIECE]; framed(frame, piece); write(piece, sizeof piece); }
    }
    if (writes && xStreamBufferSend(taping, frame, sizeof frame, 0) < sizeof frame) lost = lost + 1;

    if (beep) { for (int i = 0; i < FRAME; i++) { play[i] = 5000 * sinf(turn); turn += 2 * float(M_PI) * 660 / RATE; } beep = beep - 1; got = sizeof play; }
    else got = xStreamBufferReceive(playing, play, sizeof play, 0);
    if (got) {
      if (!loud) { digitalWrite(AMPLIFIER, HIGH); loud = true; }
      quiet = 0;
      memset((uint8_t *)play + got, 0, sizeof play - got);
      sum = 0;
      for (int i = 0; i < FRAME; i++) { both[2 * i] = both[2 * i + 1] = play[i]; sum += float(play[i]) * play[i]; }
      if (!open_) level = sqrtf(sum / FRAME) / 32768;
    } else {
      memset(both, 0, sizeof both);
      if (!open_ && !writes) level = 0;
      if (loud && ++quiet > 25) { digitalWrite(AMPLIFIER, LOW); loud = false; } // it hums, and it eats battery
    }
    size_t gone;
    i2s_channel_write(sounds.out, both, sizeof both, &gone, 100);
  }
}

// ---- The card: a WAV file that is whole even when the power goes ----
volatile int cardFree = -1;
volatile bool cardWanted = false;
char recordName[48] = "";
void cardKeeping(void *) {
  static uint8_t block[8192];
  bool mounted = false;
  uint32_t looked = 0;
  for (;;) {
    if (!mounted && (!looked || millis() - looked > 6000)) {
      looked = millis() | 1;
      mounted = SD_MMC.begin("/card", true, false); // false: a card it cannot read is left alone, never wiped
      if (mounted) SD_MMC.mkdir("/Cauta");
      cardFree = mounted ? int(min<uint64_t>((SD_MMC.totalBytes() - SD_MMC.usedBytes()) >> 20, 2000000)) : -1;
    }
    if (!mounted || !cardWanted) { delay(100); if (mounted && millis() - looked > 5000) { looked = millis(); if (File root = SD_MMC.open("/Cauta")) root.close(); else { SD_MMC.end(); mounted = false; cardFree = -1; } } continue; }
    File file = SD_MMC.open(recordName, FILE_WRITE);
    uint32_t size = 0, saved = 0;
    auto head = [&] {
      uint8_t h[44]; auto four = [&](int at, uint32_t v) { memcpy(h + at, &v, 4); };
      memcpy(h, "RIFF", 4); four(4, 36 + size); memcpy(h + 8, "WAVEfmt ", 8); four(16, 16); four(20, 1 | 1 << 16); four(24, RATE); four(28, RATE * 2); four(32, 2 | 16 << 16); memcpy(h + 36, "data", 4); four(40, size);
      const size_t end = 44 + size;
      file.seek(0); const bool fine = file.write(h, 44) == 44; file.seek(end); file.flush();
      return fine;
    };
    bool fine = file && head();
    xStreamBufferReset(taping);
    writes = fine;
    while (fine && (cardWanted || xStreamBufferBytesAvailable(taping))) {
      if (!cardWanted) writes = false;
      const size_t got = xStreamBufferReceive(taping, block, sizeof block, pdMS_TO_TICKS(300));
      if (got && file.write(block, got) != got) fine = false;
      size += got;
      if (millis() - saved > 10000) { saved = millis(); fine = fine && head(); }
    }
    writes = false;
    if (file) { head(); file.close(); }
    if (!fine) { cardWanted = false; SD_MMC.end(); mounted = false; cardFree = -1; } else cardFree = int((SD_MMC.totalBytes() - SD_MMC.usedBytes()) >> 20);
  }
}

// ---- Bluetooth ----
void arrived(const std::string &line, bool air) { // from both lines: loop() reads it
  if (air) airAt = millis() | 1; else cableAt = millis() | 1;
  auto *one = new std::string(line);
  if (xQueueSend(lines, &one, 0) != pdTRUE) delete one;
}
void heard(const int16_t *frame) { xStreamBufferSend(playing, frame, FRAME * 2, 0); }

void sending(void *) {
  uint8_t packet[PACKET];
  for (;;) {
    if (xQueueReceive(packets, packet, portMAX_DELAY) != pdTRUE || phone == 0xFFFF) continue;
    int tries = 0;
    while (!hears.notify(phone, packet, PACKET) && ++tries < 10) delay(4); // the radio is full for a moment
    if (tries >= 10) lost = lost + 1;
  }
}
void quicker(bool yes) {
  const BLEConnParams quick = {12, 24, 0, 600}, calm = {80, 160, 2, 600};
  if (phone != 0xFFFF) server.updateConnParams(phone, yes ? quick : calm);
}
void openAir() {
  BLE.begin("Cauta Pendant");
  BLE.setPower(9);
  BLE.setMTU(247);
  BLESecurity safe = BLE.getSecurity();
  safe.setIOCapability(BLEIOCapability::DisplayOnly);
  safe.setAuthenticationMode(true, true, true);
  safe.setRandomPassKey();
  safe.regenPassKeyOnConnect(true);
  safe.onPassKeyDisplay([](const BLEConnInfo &, uint32_t digits) { code = digits; });
  safe.onAuthenticationComplete([](const BLEConnInfo &who, bool fine) { code = 0; if (fine) phone = who.getHandle(); });
  server = BLE.createServer();
  server.onConnect([](BLEServer s, const BLEConnInfo &who) { s.setDataLen(who.getHandle(), 251, 2120); });
  server.onDisconnect([](BLEServer, const BLEConnInfo &who, uint8_t) { code = 0; if (who.getHandle() == phone) { phone = 0xFFFF; airAt = 0; } BLE.startAdvertising(); });
  BLEService service = server.createService(SERVICE);
  hears = service.createCharacteristic(SOUND, BLEProperty::Read | BLEProperty::Notify, BLEPermission::ReadAuthenticated);
  state = service.createCharacteristic(STATE, BLEProperty::Read | BLEProperty::Notify, BLEPermission::ReadAuthenticated);
  orders = service.createCharacteristic(ORDERS, BLEProperty::Write | BLEProperty::WriteNR, BLEPermission::WriteAuthenticated);
  voice = service.createCharacteristic(VOICE, BLEProperty::WriteNR, BLEPermission::WriteAuthenticated);
  state.onRead([](BLECharacteristic &me, const BLEConnInfo &who) { phone = who.getHandle(); me.setValue(String("v=1 pendant")); });
  orders.onWrite([](BLECharacteristic &me, const BLEConnInfo &who) {
    static Cutter cut;
    if (!cut.words) cut.words = [](const std::string &line) { arrived(line, true); };
    phone = who.getHandle();
    size_t size = 0;
    const uint8_t *in = me.getValue(&size);
    cut.add(in, size);
  });
  voice.onWrite([](BLECharacteristic &me, const BLEConnInfo &) {
    size_t size = 0;
    const uint8_t *in = me.getValue(&size);
    int16_t frame[FRAME];
    if (size == PACKET && Unpacker::unpack(in, frame)) heard(frame);
  });
  server.start();
  BLEAdvertising sign = BLE.getAdvertising();
  sign.addServiceUUID(SERVICE);
  sign.setInterval(200, 400);
  sign.start();
}

void reading(void *) { // the cable, all the time, so that no piece of the voice is lost
  Cutter cut;
  cut.words = [](const std::string &line) { arrived(line, false); };
  cut.sound = heard;
  static uint8_t in[1024];
  for (;;) {
    const int got = Serial.available() ? Serial.read(in, min<int>(Serial.available(), sizeof in)) : 0;
    if (got > 0) cut.add(in, got); else delay(4);
  }
}

// ---- Everything together ----
void *roomy(size_t size) { return ps_malloc(size); }
StreamBufferHandle_t stream(size_t size) { return xStreamBufferCreateWithCaps(size, 1, MALLOC_CAP_SPIRAM); }

void setup() {
  Serial.setRxBufferSize(16384); Serial.setTxBufferSize(16384);
  Serial.begin(115200);
  Serial.setTxTimeoutMs(0);
  cable = xSemaphoreCreateMutex();
  lines = xQueueCreate(64, sizeof(std::string *)); packets = xQueueCreate(40, PACKET);
  playing = stream(RATE * 2 * 6); taping = stream(RATE * 2 * 4); // 6 and 4 seconds
  canvas.points = (uint16_t *)roomy(SIDE * SIDE * 2);
  if (!canvas.points || !playing || !taping) for (;;) { Serial.println("v=1 pendant parts=no-memory"); delay(2000); } // PSRAM is off or missing
  ring.begin(roomy);
  canvas.clear();

  kept.begin("cauta");
  face.choice.voice = kept.getBool("voice", true); face.choice.light = kept.getInt("light", 200);
  face.say = tell;
  face.hush = [] { xStreamBufferReset(playing); };
  face.chosen = [] { kept.putBool("voice", face.choice.voice); tell(face.choice.voice ? "voice on" : "voice off"); };
  face.record = [](bool on) {
    if (on && cardFree < 0) return false;
    if (on) {
      const time_t at = face.time(millis()); struct tm t; gmtime_r(&at, &t);
      if (at) snprintf(recordName, sizeof recordName, "/Cauta/%04d-%02d-%02d %02d.%02d.%02d.wav", t.tm_year + 1900, t.tm_mon + 1, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec);
      else snprintf(recordName, sizeof recordName, "/Cauta/recording %lu.wav", (unsigned long)esp_random());
      face.recordedName = recordName;
    }
    cardWanted = on;
    return on;
  };

  pinMode(KEY, INPUT_PULLUP); pinMode(CARD_SELECT, OUTPUT); digitalWrite(CARD_SELECT, HIGH);
  Wire.begin(BUS_DATA, BUS_CLOCK, 400000); Wire.setTimeOut(50);
  auto note = [](const char *name, bool fine) { if (fine) parts += (parts.length() ? "," : "") + String(name); return fine; };
  note("power", power.begin());
  note("screen", screen.begin());
  note("touch", touchFine = glass.begin());
  note("clock", get(CLOCK_CHIP, 0x00) >= 0);
  const bool sound = sounds.begin();
  note("microphones", sounds.ears); note("speaker", sounds.mouth);
  if (const int64_t utc = clockRead()) face.setClock(utc, kept.getInt("away", 0), millis());
  SD_MMC.setPins(CARD_CLOCK, CARD_ORDER, CARD_DATA);
  if (sound || sounds.in) xTaskCreatePinnedToCore(sounding, "sounding", 6144, nullptr, 12, nullptr, 0);
  xTaskCreatePinnedToCore(reading, "reading", 6144, nullptr, 8, nullptr, 0);
  xTaskCreatePinnedToCore(cardKeeping, "card", 6144, nullptr, 3, nullptr, 0);
  xTaskCreatePinnedToCore(sending, "sending", 4096, nullptr, 9, nullptr, 0);
  openAir();
  face.wake(millis());
}

void own(const std::string &order) { // from try_board.py: to try the board
  if (order == "!tone") beep = 50;
  else if (order == "!listen") { cableAt = millis() | 1; open_ = true; }
  else if (order == "!quiet") open_ = false;
  else if (order == "!forget") { BLE.getSecurity().deleteAllBonds(); delay(300); ESP.restart(); }
  else if (order.rfind("!show ", 0) == 0) { face.show(order.substr(6).c_str()); face.wake(millis()); }
  else if (order.rfind("!light ", 0) == 0) { face.choice.light = constrain(atoi(order.c_str() + 7), 10, 255); kept.putInt("light", face.choice.light); }
  else if (order.rfind("!volume ", 0) == 0) sounds.volume(constrain(atoi(order.c_str() + 8), 0, 85));
}

void loop() {
  static uint32_t told = 0, looked = 0, drew = 0, touched = 0;
  static bool down = false, keyWas = false, slow = false;
  static float x = 0, y = 0;
  static int misses = 0, touches = 0;
  const uint32_t now = millis();

  std::string *line;
  while (xQueueReceive(lines, &line, 0) == pdTRUE) {
    if ((*line)[0] == '!') own(*line);
    else if (*line == "hush") face.hush();
    else {
      face.take(*line, now);
      static bool set = false;
      if (!set && line->rfind("clock ", 0) == 0) { set = true; clockWrite(atoll(line->c_str() + 6)); if (kept.getInt("away", 0) != face.away()) kept.putInt("away", face.away()); }
    }
    delete line;
  }

  if (touchFine && (down || digitalRead(TOUCH_SAYS) == LOW || now - touched > 40)) {
    touched = now;
    if (glass.read(x, y)) { if (!down) touches++; down = true; misses = 0; face.touch(x, y, true, now); }
    else if (down && ++misses > 2) { down = false; face.touch(x, y, false, now); } // one empty answer is not a lifted finger
  }
  const bool key = digitalRead(KEY) == LOW;
  if (key != keyWas) { keyWas = key; face.key(key, now); delay(15); }

  if (now - looked > 250) {
    looked = now;
    if (power.pressed()) face.sleepNow(now);
    static int turn = 0;
    if (turn++ % 8 == 0) {
      face.board.battery = power.percent(); face.board.charging = power.charging(); face.board.power = power.cable(); face.board.card = cardFree;
      if (face.recording && !cardWanted) { face.recording = false; face.fresh = true; } // the card was full or pulled out
    }
    face.board.cable = byCable(); face.board.air = byAir();
  }
  if (face.board.code != code) { face.board.code = code; face.wake(now); face.fresh = true; }
  face.board.loud = level;

  const bool wants = face.talking;
  static bool wanted = false;
  if (wants != wanted) { wanted = wants; if (wants) quicker(true); open_ = wants; }

  static uint32_t frames = 0, spent = 0;
  if (face.draw(canvas, ring, now)) { const uint32_t from = micros(); screen.show(canvas.points); spent = micros() - from; drew = millis() - now; frames++; }
  screen.light(face.brightness(now));

  static uint16_t knew = 0xFFFF;
  if (knew != phone) { knew = phone; told = now - 60000; } // a phone that has just come hears at once how it is
  if (now - told > (toPhone() ? 20000 : 5000)) {
    told = now;
    char words[230];
    snprintf(words, sizeof words, "v=1 pendant battery=%d charging=%d power=%d card=%d voice=%d link=%s parts=%s touches=%d picture=%lu/%lu frames=%lu lost=%lu memory=%u\n", face.board.battery, face.board.charging, face.board.power, int(cardFree),
             face.choice.voice, byCable() ? "cable" : byAir() ? "air" : "none", parts.c_str(), touches, (unsigned long)drew, (unsigned long)spent / 1000, (unsigned long)frames, (unsigned long)lost, unsigned(ESP.getFreeHeap() / 1024));
    write((const uint8_t *)words, strlen(words));
    if (phone != 0xFFFF && state.getSubscribedCount()) state.notify(phone, (const uint8_t *)words, strlen(words));
    if (!face.talking && !face.busy()) quicker(false);
  }
  const bool rests = face.asleep(now) && !face.board.power && !writes;
  if (rests != slow) { slow = rests; setCpuFrequencyMhz(rests ? 80 : 240); }
  delay(rests ? 40 : 2);
}
