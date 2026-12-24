// What the pendant shows and what a finger on it does. It knows nothing about the board: lines of text come in from Cauta,
// touches come in from the glass, a picture and short orders go out. So test/ runs exactly this on the Mac.
//
// From Cauta, one fact a line:   name, a space, the words (\n for a new line, a tab between parts)
// To Cauta:                      talk 1, talk 0, yes 12, no 12, stop, light on|off|60, music toggle|next|previous|louder|quieter
#pragma once
#include <functional>
#include "paint.h"

class Face {
public:
  // What the board itself knows. battery -1: none. card: free megabytes, -1: no card
  struct { int battery = -1; bool charging = false, power = true; int card = -1; bool cable = false, air = false; float loud = 0; uint32_t code = 0; } board;
  struct { bool voice = true; int light = 200; } choice; // kept by the board
  bool recording = false; uint32_t recordedFrom = 0; std::string recordedName;
  std::function<void(const std::string &)> say = [](const std::string &) {}; // to Cauta
  std::function<bool(bool)> record = [](bool) { return false; };              // on the card. Tells whether it runs now
  std::function<void()> hush = [] {}, chosen = [] {}, forget = [] {};         // stop the voice; a choice changed; forget the phones
  bool talking = false; // a finger is on it, or the key is down: the microphones are open
  uint32_t heardFrom = 0; // when Cauta last sent something

  // ---- From Cauta ----
  void take(const std::string &line, uint32_t now) {
    const size_t gap = line.find(' ');
    const std::string name = line.substr(0, gap);
    std::string words = gap == std::string::npos ? "" : line.substr(gap + 1);
    for (size_t at = 0; (at = words.find('\\', at)) != std::string::npos && at + 1 < words.size(); at++) words.replace(at, 2, words[at + 1] == 'n' ? "\n" : std::string(1, words[at + 1]));
    const bool first = !heardFrom;
    heardFrom = now | 1;
    if (name == "clock") { epoch = strtoll(words.c_str(), nullptr, 10); const size_t t = words.find('\t'); offset = t == std::string::npos ? 0 : atoi(words.c_str() + t + 1); clockAt = now; fresh = true; return; }
    if (name == "mood") {
      if (words == mood) return;
      if (words == "listening" || words == "thinking" || words == "answering" || words == "speaking") { if (hidden) scroll = pull = 0; hidden = false; note.clear(); wake(now); }
      if (words == "thinking") { scroll = pull = 0; answer.clear(); }
      if (first && words == "done") hidden = true; // an old answer
      mood = words; moodAt = now;
    }
    else if (name == "heard") heard = words;
    else if (name == "doing") doing = words;
    else if (name == "answer") {
      answer = words; wrapped.clear();
      for (size_t at = 0; at < answer.size(); at = std::min(answer.find('\n', at), answer.size() - 1) + 1) if (answer.compare(at, 2, "- ") == 0) answer.replace(at, 1, "•");
    }
    else if (name == "note") { note = words; noteAt = now; if (!words.empty()) wake(now); }
    else if (name == "ask") { ask = words; askSent = false; if (!words.empty()) wake(now); }
    else if (name == "weather") weather = words;
    else if (name == "today") today = words;
    else if (name == "light") { if (!turned || now - turned > 2500) light = words; }
    else if (name == "music") music = words;
    else if (name == "devices") devices = words;
    else if (name == "job") job = words;
    fresh = true;
  }

  // ---- The finger, and the key ----
  void key(bool down, uint32_t now) {
    if (down) { wake(now); if (!talking) begin(now); } else if (talking) end(now);
  }
  void sleepNow(uint32_t now) { if (asleep(now)) wake(now); else awakeUntil = dimUntil = now; fresh = true; }
  void touch(float x, float y, bool down, uint32_t now) {
    if (down && !finger.down) {
      finger = {true, asleep(now), false, false, x, y, x, y, now};
      wake(now); fresh = true;
      if (!finger.woke) finger.onArc = page == LIGHT && plain(now) && fabsf(far_off(x - MIDDLE, y - MIDDLE) - ARC) < 34 && !light.empty();
      return;
    }
    if (down) {
      wake(now);
      const float dx = x - finger.x, dy = y - finger.y;
      if (finger.woke) return;
      if (finger.onArc) { turnLight(x, y, now); finger.x = x; finger.y = y; return; }
      if (!finger.moved && far_off(x - finger.x0, y - finger.y0) > 20) {
        finger.moved = true;
        finger.sideways = fabsf(x - finger.x0) > fabsf(y - finger.y0);
      }
      if (finger.moved && !talking) {
        if (finger.sideways && plain(now)) slide += dx;
        else if (!finger.sideways && reading(now)) { scroll -= dy; speed = -dy; }
        fresh = true;
      }
      finger.x = x; finger.y = y;
      return;
    }
    if (!finger.down) return;
    finger.down = false; fresh = true;
    if (talking) return end(now);
    if (finger.woke) return;
    if (finger.onArc) { say("light " + std::to_string(number(light, 1))); return; }
    if (finger.moved) {
      if (finger.sideways && plain(now)) { if (fabsf(slide) > 70) { const int to = page + (slide < 0 ? 1 : -1); if (to >= 0 && to < PAGES) { page = to; slide += slide < 0 ? SIDE : -SIDE; } } }
      else if (finger.sideways && !plain(now) && ask.empty() && fabsf(finger.x - finger.x0) > 90) dismiss();
      return;
    }
    tap(finger.x, finger.y, now);
  }

  // ---- Every moment ----
  bool plain(uint32_t) const { return !board.code && ask.empty() && !talking && note.empty() && (mood == "rest" || hidden); } // the pages are in view
  bool reading(uint32_t) const { return !board.code && ask.empty() && note.empty() && !talking && !hidden && (mood == "answering" || mood == "speaking" || mood == "done"); }
  bool asleep(uint32_t now) const { return int32_t(now - awakeUntil) >= 0 && !busy(); }
  bool busy() const { return talking || recording || board.code || !ask.empty() || (!hidden && (mood == "listening" || mood == "thinking" || mood == "answering" || mood == "speaking")); }
  int brightness(uint32_t now) const { return asleep(now) ? (board.power ? 40 : 0) : int32_t(now - dimUntil) >= 0 && !busy() ? choice.light / 3 : choice.light; }
  bool linked(uint32_t now) const { return heardFrom && int32_t(now - heardFrom) < 30000; }

  bool draw(Canvas &c, Ring &ring, uint32_t now) { // true: there is a new picture
    if (finger.down && !finger.woke && !finger.moved && !finger.onArc && !talking && now - finger.since > 380 && ask.empty() && !board.code && !button(finger.x, finger.y)) begin(now);
    if (!note.empty() && now - noteAt > 20000) { note.clear(); say("seen"); fresh = true; }
    if (mood == "done" && !hidden && now - moodAt > 60000 && asleep(now)) dismiss();
    if (talking && now - talkFrom > 60000) end(now); // a finger that forgot itself
    const bool dark = asleep(now), moves = !dark && (busy() || finger.down || fabsf(slide) > .5f || fabsf(speed) > .3f);
    if (!finger.down && slide != 0) { slide *= .72f; if (fabsf(slide) < 1) slide = 0; fresh = true; }
    if (!finger.down && speed != 0) { scroll += speed; speed *= .92f; if (fabsf(speed) < .3f) speed = 0; fresh = true; }
    const int minute = int(time(now) / 60);
    if (minute != drawnMinute || dark != wasDark) fresh = true;
    if (dark && !board.power) { wasDark = dark; return false; }
    if (!fresh && now - drawnAt < uint32_t(moves ? 33 : dark ? 60000 : 90)) return false;
    fresh = false; drawnAt = now; drawnMinute = minute; wasDark = dark;
    c.from = 0; c.to = SIDE; c.fadeTop = c.fadeBottom = 0; c.shift = 0;
    c.clear();
    const float t = now / 1000.f;
    if (dark) return clockAlone(c, now), true;
    loud += (std::clamp(board.loud * 9, 0.f, 1.f) - loud) * .35f;
    if (board.code) code(c), ring.draw(c.points, t * .5f, .3f, .7f, 0);
    else if (!ask.empty()) question(c), ring.draw(c.points, t * .5f, .3f, .85f, 0, AMBER, 0xFFD9A0);
    else if (talking || (mood == "listening" && !hidden)) listening(c, now), ring.draw(c.points, t * 1.1f, .25f + loud * .9f, .8f + loud * .3f, 0);
    else if (!note.empty()) notice(c), ring.draw(c.points, t * .5f, .3f, .75f, 0);
    else if (mood == "thinking" && !hidden) thinking(c, now), ring.draw(c.points, t * 2.1f, .55f, 1, 1);
    else if (reading(now)) reply(c, now), ring.draw(c.points, t * (mood == "done" ? .3f : 1.4f), mood == "speaking" ? .2f + loud * .7f : .12f, mood == "done" ? .4f : .8f, 0);
    else {
      for (int one = 0; one < PAGES; one++) {
        c.shift = (one - page) * SIDE + slide;
        if (fabsf(c.shift) < SIDE) show(c, one, now);
      }
      c.shift = 0;
      for (int one = 0; one < PAGES; one++) c.disc(MIDDLE + (one - (PAGES - 1) / 2.f) * 15, 408, one == page ? 3.4f : 2.4f, one == page ? MINT : SOFT, one == page ? 1 : .45f);
      ring.draw(c.points, t * .35f, .22f, linked(now) ? .5f : .2f, 0, linked(now) ? MINT : SOFT, linked(now) ? LIME : SOFT);
    }
    if (recording) c.disc(MIDDLE, 40, 6, RED, .6f + .4f * sinf(t * 4));
    return true;
  }

  void show(const char *name) { page = std::string(name) == "light" ? LIGHT : std::string(name) == "music" ? MUSIC : std::string(name) == "today" ? TODAY : std::string(name) == "devices" ? DEVICES : std::string(name) == "job" ? JOB : std::string(name) == "record" ? RECORD : HOME; slide = 0; fresh = true; }
  int64_t time(uint32_t now) const { return epoch ? epoch + int32_t(now - clockAt) / 1000 + offset : 0; }
  void setClock(int64_t utc, int away, uint32_t now) { if (!epoch) { epoch = utc; offset = away; clockAt = now; fresh = true; } } // from the board's own clock
  int away() const { return offset; }
  bool showsOldAnswer() const { return hidden; }
  void wake(uint32_t now) { if (asleep(now)) fresh = true; dimUntil = now + 25000; awakeUntil = now + (board.power ? 90000 : 12000); }
  bool fresh = true;

private:
  enum { HOME, TODAY, LIGHT, MUSIC, JOB, RECORD, DEVICES, PAGES };
  static constexpr float ARC = 160;
  std::string mood = "rest", heard, doing, answer, note, ask, weather, today, light, music, devices, job;
  std::vector<std::string> wrapped;
  int page = HOME;
  float slide = 0, scroll = 0, speed = 0, pull = 0, loud = 0;
  bool hidden = false, askSent = false, wasDark = false;
  uint32_t moodAt = 0, noteAt = 0, awakeUntil = 90000, dimUntil = 25000, drawnAt = 0, talkFrom = 0, clockAt = 0, turned = 0;
  int drawnMinute = -1, offset = 0;
  int64_t epoch = 0;
  struct { bool down = false, woke = false, moved = false, sideways = false; float x0 = 0, y0 = 0, x = 0, y = 0; uint32_t since = 0; bool onArc = false; } finger;

  static std::string part(const std::string &words, int which, char gap = '\t') {
    size_t at = 0;
    while (which-- > 0) { at = words.find(gap, at); if (at == std::string::npos) return ""; at++; }
    return words.substr(at, words.find(gap, at) - at);
  }
  static int number(const std::string &words, int which) { return atoi(part(words, which).c_str()); }

  void begin(uint32_t now) { hush(); talking = true; talkFrom = now; heard.clear(); note.clear(); hidden = false; mood = "listening"; moodAt = now; fresh = true; say("talk 1"); }
  void end(uint32_t now) { talking = false; mood = "thinking"; moodAt = now; doing.clear(); fresh = true; say("talk 0"); }
  void dismiss() { hidden = true; scroll = speed = 0; if (mood == "speaking" || mood == "answering") { hush(); say("stop"); } fresh = true; }

  bool button(float x, float y) const { // where a long touch does not mean talking
    return page == LIGHT || page == MUSIC || page == RECORD || (page == DEVICES && y > 330) ? !reading(0) && (note.empty() && (mood == "rest" || hidden)) && far_off(x - MIDDLE, y - MIDDLE) < 200 : false;
  }
  void turnLight(float x, float y, uint32_t now) {
    float at = atan2f(x - MIDDLE, -(y - MIDDLE)) * 180 / float(M_PI); // 0 is up
    at = std::clamp(at, -135.f, 135.f);
    const int much = std::clamp(int(lroundf((at + 135) / 270 * 100)), 1, 100);
    if (much == number(light, 1) && number(light, 0)) return;
    const bool told = now - turned > 250;
    light = "1\t" + std::to_string(much) + "\t" + part(light, 2);
    if (told) { turned = now; say("light " + std::to_string(much)); }
    fresh = true;
  }
  void tap(float x, float y, uint32_t now) {
    if (board.code) return;
    if (!ask.empty()) {
      if (askSent || y < 300) return;
      say(std::string(x > MIDDLE ? "yes " : "no ") + part(ask, 0)); askSent = true;
      return;
    }
    if (!note.empty()) { note.clear(); say("seen"); return; }
    if (!hidden && mood != "rest") { if (mood == "listening") return; return dismiss(); }
    if (page == LIGHT && !light.empty() && far_off(x - MIDDLE, y - MIDDLE) < 120) {
      const bool on = number(light, 0);
      light = std::string(on ? "0" : "1") + light.substr(light.find('\t')); turned = now;
      say(on ? "light off" : "light on");
    } else if (page == MUSIC) {
      if (y > 215 && y < 330) say(x < 175 ? "music previous" : x > 291 ? "music next" : "music toggle");
      else if (y >= 330) say(x < MIDDLE ? "music quieter" : "music louder");
      if (y > 215 && y < 330 && x >= 175 && x <= 291 && !music.empty()) music[0] = music[0] == '1' ? '0' : '1';
    } else if (page == RECORD && board.card >= 0) {
      const bool runs = record(!recording);
      if (runs != recording) { recording = runs; recordedFrom = now; }
    } else if (page == DEVICES && y > 330) { choice.voice = !choice.voice; if (!choice.voice) hush(); chosen(); }
  }

  // ---- The screens ----
  static std::string clock(int64_t at) { char out[8]; snprintf(out, sizeof out, "%02d:%02d", int(at / 3600 % 24), int(at / 60 % 60)); return out; }
  static std::string day(int64_t at) {
    static const char *DAYS[] = {"Thu", "Fri", "Sat", "Sun", "Mon", "Tue", "Wed"}, *MONTHS[] = {"January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"};
    int64_t z = at / 86400 + 719468; const int64_t era = z / 146097; const unsigned doe = z - era * 146097, yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365, doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    return std::string(DAYS[at / 86400 % 7]) + " " + std::to_string(doy - (153 * mp + 2) / 5 + 1) + " " + MONTHS[mp < 10 ? mp + 2 : mp - 10];
  }
  static void battery(Canvas &c, float x, float y, int percent, bool charging) {
    c.block(x, y, 30, 16, 5, SOFT, .35f);
    const float wide = std::max(4.f, 26 * percent / 100.f);
    c.block(x - 13 + wide / 2, y, wide, 12, 3.5f, charging ? MINT : percent <= 20 ? AMBER : INK);
    c.block(x + 17.5f, y, 3, 7, 1.5f, SOFT, .5f);
  }
  static void centredLines(Canvas &c, const Letters &set, const std::string &words, float middle, float width, int most, Colour colour, float step) {
    std::vector<std::string> all = lines_of(set, words, width);
    if (int(all.size()) > most) { all.resize(most); all.back() = shortened(set, all.back() + " …", width); }
    float base = middle - (all.size() - 1) * step / 2 + set.size * .35f;
    for (auto &line : all) { c.centred(set, base, line, colour); base += step; }
  }

  void clockAlone(Canvas &c, uint32_t now) { // moves a little every minute, so that nothing burns in
    const int64_t at = time(now); const int m = at / 60;
    c.shift = (m * 7 % 9 - 4) * 3; c.centred(CLOCK, 275 + (m * 5 % 7 - 3) * 5, at ? clock(at) : "", 0x9DB5A9);
  }
  void show(Canvas &c, int which, uint32_t now) {
    const int64_t at = time(now);
    switch (which) {
      case HOME: {
        if (board.battery >= 0) battery(c, MIDDLE - 2, 76, board.battery, board.charging);
        if (at) c.centred(CLOCK, 214, clock(at), INK), c.centred(TEXT, 272, day(at), SOFT);
        else c.centred(BIG, 215, "Hello", INK);
        const std::string next = part(today, 0, '\n');
        if (!linked(now)) centredLines(c, SMALL, heardFrom ? "Looking for Cauta" : "Connect me to your Mac,\nor open Cauta on iPhone", at ? 334 : 280, 330, 3, AMBER, 30);
        else {
          if (!job.empty()) c.centred(SMALL, 322, shortened(SMALL, part(job, 0), 290), MINT);
          else if (!next.empty()) { const std::string t = part(next, 0) + "  ", w = shortened(SMALL, part(next, 1), 230); const float x = MIDDLE - width_of(SMALL, (t + w).c_str()) / 2; c.words(SMALL, c.words(SMALL, x, 322, t, MINT), 322, w, INK); }
          if (!weather.empty()) c.centred(SMALL, 354, part(weather, 0) + "°  " + part(weather, 1), SOFT);
          else c.centred(SMALL, 354, "Hold to talk", SOFT);
        }
        break;
      }
      case TODAY: {
        c.centred(TEXT, 104, "Today", SOFT);
        if (!weather.empty()) c.centred(BIG, 160, part(weather, 0) + "°  " + part(weather, 1), INK);
        int row = 0;
        for (; row < 3; row++) {
          const std::string one = part(today, row, '\n');
          if (one.empty()) break;
          const float y = 212 + row * 58;
          c.glass(MIDDLE, y, 340, 48, 24);
          const float x = c.words(SMALL, 82, y + 8, part(one, 0), MINT);
          c.words(SMALL, x + 14, y + 8, shortened(SMALL, part(one, 1), 384 - x - 14), INK);
        }
        if (!row) centredLines(c, SMALL, "No reminders.\nHold and say: remind me at six", 264, 330, 3, SOFT, 32);
        break;
      }
      case LIGHT: {
        if (light.empty()) {
          c.dial(ARC, 11, -135, TEAL, LIME);
          centredLines(c, TEXT, "I can't reach\nyour lamps", MIDDLE, 260, 3, SOFT, 38); break; }
        const bool on = number(light, 0); const int much = number(light, 1); const float end = -135 + 270 * much / 100.f;
        c.dial(ARC, 11, on ? end : -135, TEAL, LIME);
        if (on) {
          const float a = end * float(M_PI) / 180; c.disc(MIDDLE + ARC * sinf(a), MIDDLE - ARC * cosf(a), 16, 0xFFFFFF);
        }
        c.centred(BIG, 236, on ? std::to_string(much) + "%" : "Off", on ? INK : SOFT);
        c.centred(SMALL, 274, shortened(SMALL, part(light, 2).empty() ? "Light" : part(light, 2), 220), SOFT);
        c.centred(SMALL, 350, on ? "Tap: off" : "Tap: on", SOFT, .7f);
        break;
      }
      case MUSIC: {
        const bool plays = number(music, 0);
        centredLines(c, TEXT, part(music, 1).empty() ? "Nothing plays" : part(music, 1), part(music, 2).empty() ? 160 : 134, 310, 2, INK, 36);
        if (!part(music, 2).empty()) c.centred(SMALL, 196, shortened(SMALL, part(music, 2), 300), SOFT);
        c.glass(MIDDLE, 272, 92, 92, 46, MINT, 1.5f); c.glass(118, 272, 72, 72, 36); c.glass(348, 272, 72, 72, 36);
        if (plays) { c.line(222, 256, 222, 288, 4.5f, INK); c.line(244, 256, 244, 288, 4.5f, INK); } else play(c, 236, 272, 17, 1);
        play(c, 343, 272, 11, 1); c.line(360, 262, 360, 282, 2.5f, INK); play(c, 123, 272, 11, -1); c.line(106, 262, 106, 282, 2.5f, INK);
        c.glass(188, 358, 74, 48, 24); c.glass(278, 358, 74, 48, 24);
        c.line(178, 358, 198, 358, 2.2f, INK); c.line(268, 358, 288, 358, 2.2f, INK); c.line(278, 348, 278, 368, 2.2f, INK);
        break;
      }
      case JOB: {
        c.centred(TEXT, 112, "Cauta's computer", SOFT);
        if (job.empty()) { centredLines(c, TEXT, "Nothing to do.\nHold and give it a job", 236, 330, 4, INK, 40); break; }
        centredLines(c, TEXT, part(job, 0), 192, 330, 3, INK, 38);
        c.glass(MIDDLE, 304, 340, 84, 30, part(job, 2) == "asks" ? AMBER : GLASS);
        centredLines(c, SMALL, part(job, 1), 304, 300, 2, part(job, 2) == "asks" ? AMBER : MINT, 30);
        break;
      }
      case RECORD: {
        c.centred(TEXT, 112, "Record", SOFT);
        if (board.card < 0) { centredLines(c, TEXT, "Put in a memory card\n(FAT32)", 236, 330, 4, INK, 40); break; }
        c.ring(MIDDLE, 226, 54, 3, INK, .8f);
        if (recording) c.block(MIDDLE, 226, 40, 40, 9, RED); else c.disc(MIDDLE, 226, 42, RED);
        if (recording) { const int s = (now - recordedFrom) / 1000; char out[16]; snprintf(out, sizeof out, "%d:%02d", s / 60, s % 60); c.centred(BIG, 338, out, INK); }
        else c.centred(SMALL, 326, recordedName.empty() ? "Tap to start" : "Saved on the card", SOFT);
        if (!recording) { char out[32]; snprintf(out, sizeof out, "%d hours fit", int(board.card / 115)); c.centred(SMALL, 358, out, SOFT, .7f); }
        break;
      }
      case DEVICES: {
        c.centred(TEXT, 98, "Devices", SOFT);
        std::vector<std::string> rows = {"Pendant\t" + (board.battery < 0 ? std::string() : std::to_string(board.battery)) + "\t" + (board.charging ? "1" : "0") + "\t" + (board.battery < 0 ? "no battery" : "")};
        for (int i = 0; rows.size() < 5; i++) { const std::string one = part(devices, i, '\n'); if (one.empty()) break; rows.push_back(one); }
        float y = 140;
        for (auto &one : rows) {
          c.words(SMALL, 92, y + 8, shortened(SMALL, part(one, 0), 160), INK);
          if (!part(one, 1).empty()) { const std::string p = part(one, 1) + "%"; battery(c, 354, y, number(one, 1), number(one, 2)); c.words(SMALL, 328 - width_of(SMALL, p.c_str()), y + 8, p, SOFT); }
          else { const std::string p = shortened(SMALL, part(one, 3), 140); c.words(SMALL, 372 - width_of(SMALL, p.c_str()), y + 8, p, SOFT); }
          y += 41;
        }
        c.glass(MIDDLE, 362, 200, 46, 23, choice.voice ? MINT : GLASS, choice.voice ? 1.5f : 1);
        c.centred(SMALL, 370, choice.voice ? "Voice on" : "Voice off", choice.voice ? MINT : SOFT);
        break;
      }
    }
  }
  static void play(Canvas &c, float x, float y, float s, float way) { // a triangle with round corners
    c.shape(x - s * 1.2f, y - s * 1.2f, x + s * 1.2f, y + s * 1.2f, INK, 1, [=](float a, float b) { const float u = (a - x) * way, v = fabsf(b - y); return std::max(-u - s * .62f, u * .53f + v * .85f - s * .47f) - 2; });
  }
  void code(Canvas &c) {
    char out[12]; snprintf(out, sizeof out, "%03u %03u", unsigned(board.code / 1000), unsigned(board.code % 1000));
    c.centred(TEXT, 170, "Type on your iPhone", SOFT); c.centred(BIG, 248, out, INK);
  }
  void question(Canvas &c) {
    centredLines(c, TEXT, part(ask, 1), part(ask, 2).empty() ? 196 : 164, 330, 4, INK, 37);
    if (!part(ask, 2).empty()) centredLines(c, SMALL, part(ask, 2), 258, 340, 2, SOFT, 28);
    c.glass(150, 340, 140, 64, 32); c.glass(316, 340, 140, 64, 32, AMBER, askSent ? .5f : 2.2f);
    c.centred(TEXT, 350, "No", INK, askSent ? .4f : 1, 150); c.centred(TEXT, 350, "Yes", AMBER, askSent ? .4f : 1, 316);
  }
  void listening(Canvas &c, uint32_t now) {
    c.centred(SMALL, 104, "Listening", MINT);
    if (heard.empty()) return centredLines(c, BIG, linked(now) ? "Go ahead" : "I have no line\nto Cauta", MIDDLE, 330, 2, linked(now) ? INK : AMBER, 50);
    std::vector<std::string> all = lines_of(TEXT, heard, 340);
    const int from = std::max(0, int(all.size()) - 6);
    float y = MIDDLE + 10 - (all.size() - from - 1) * 19;
    for (size_t i = from; i < all.size(); i++, y += 38) c.centred(TEXT, y, all[i], INK);
  }
  void thinking(Canvas &c, uint32_t) {
    if (!heard.empty()) centredLines(c, SMALL, heard, 140, 310, 2, SOFT, 30);
    centredLines(c, doing.empty() ? BIG : TEXT, doing.empty() ? "One moment" : doing, 246, 330, 3, INK, 40);
  }
  void reply(Canvas &c, uint32_t) {
    if (wrapped.empty()) wrapped = lines_of(TEXT, answer, 344);
    const float tall = wrapped.size() * 38.f, room = 268, most = std::max(0.f, tall - room);
    if (!finger.down) { if (scroll < 0) { scroll *= .7f; speed = 0; fresh = scroll < -.5f; } else if (scroll > most) { scroll = most + (scroll - most) * .7f; speed = 0; fresh = scroll > most + .5f; } }
    c.from = 84; c.to = 382; c.fadeTop = scroll > 2 ? 40 : 0; c.fadeBottom = scroll < most - 2 ? 46 : 0;
    float y = (tall < room ? MIDDLE - tall / 2 : 98) + 28 - scroll;
    for (auto &line : wrapped) {
      if (y > 60 && y < 420) { if (tall < room) c.centred(TEXT, y, line, INK); else c.words(TEXT, 62, y, line, INK); }
      y += 38;
    }
    c.from = 0; c.to = SIDE; c.fadeTop = c.fadeBottom = 0;
    if (most > 0) c.arc(MIDDLE, MIDDLE, 196, 2, 90 - 12 + 24 * std::clamp(scroll / most, 0.f, 1.f) - 6, 90 - 12 + 24 * std::clamp(scroll / most, 0.f, 1.f) + 6, SOFT, .8f);
  }
  void notice(Canvas &c) { c.centred(SMALL, 112, "Cauta", MINT); centredLines(c, TEXT, note, MIDDLE, 330, 6, INK, 39); c.centred(SMALL, 372, "Tap: okay", SOFT, .8f); }
};
