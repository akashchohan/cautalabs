// Every screen as a picture, on the Mac:  test/try.sh look
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include "../face.h"
static uint16_t points[SIDE * SIDE];
static void save(const std::string &name) {
  FILE *f = fopen((name + ".ppm").c_str(), "wb");
  fprintf(f, "P6 %d %d 255\n", SIDE, SIDE);
  for (int i = 0; i < SIDE * SIDE; i++) {
    const int x = i % SIDE - MIDDLE, y = i / SIDE - MIDDLE; const uint16_t p = x * x + y * y > 233 * 233 ? 0x2124 : points[i];
    const uint8_t c[3] = {uint8_t(p >> 8 & 0xF8), uint8_t(p >> 3 & 0xFC), uint8_t(p << 3)}; fwrite(c, 1, 3, f);
  }
  fclose(f);
}
int main(int, char **argv) {
  const std::string to = std::string(argv[1]) + "/";
  Canvas c{points}; static Ring ring; ring.begin(malloc);
  uint32_t now = 1000;
  auto face = [&](std::initializer_list<const char *> lines) {
    Face f; f.board.battery = 80; f.board.card = 29000; f.board.cable = true;
    for (auto line : {"clock 1766591040\t0", "mood rest", "weather 9\tCloudy", "today 18:00\tCall the workshop about the hinge\\n19:30\tDinner\\n21:00\tCharge the glasses", "light 1\t62\tBedroom", "music 1\tClair de lune\tClaude Debussy", "devices iPhone\t82\t0\t\\nGlasses\t58\t0\t\\nMac\t\t0\thelps\\nRaspberry Pi\t\t0\t51 °C"}) f.take(line, now);
    for (auto line : lines) f.take(line, now);
    return f;
  };
  auto shot = [&](Face f, const char *name) { f.fresh = true; if (!f.draw(c, ring, now)) f.fresh = true, f.draw(c, ring, now); save(to + name); };
  shot(face({}), "01-home");
  for (auto name : {"today", "light", "music", "job", "record", "devices"}) { Face f = face({"job Compare three batteries\tReading page 4 of the shop\tworking"}); f.show(name); shot(f, (std::string("02-") + name).c_str()); }
  { Face f = face({"mood listening", "heard What do I have to do before the workshop closes"}); f.board.loud = .06f; for (int i = 0; i < 12; i++) f.fresh = true, f.draw(c, ring, now); shot(f, "03-listening"); }
  shot(face({"mood thinking", "heard What do I have to do before the workshop closes", "doing Looks at your reminders"}), "04-thinking");
  shot(face({"mood done", "mood thinking", "mood answering", "answer Call them before six about the hinge. Bring the printed ring too, it’s on your desk."}), "05-answer");
  { Face f = face({"mood thinking", "mood done", "answer The ring holds the glass. The plate behind it keeps the battery off the board, so nothing presses on it.\\n\\nThree things to check before you print:\\n- the size of the magnetic pins\\n- the plug of your converter, from the front of the glass\\n- how thick the chain is, with its small ring at the end\\n\\nPrint the ring first, because it is quick and shows at once whether the glass fits."}); shot(f, "06-long");
    f.touch(233, 300, true, now); for (int y = 300; y > 120; y -= 20) f.touch(233, y, true, now); f.touch(233, 120, false, now); shot(f, "07-scrolled"); }
  shot(face({"ask 12\tDelete 3 files from Documents?\tDraft one.pages, Draft two.pages"}), "08-ask");
  shot(face({"note Your glasses are at 20%. Time to charge them."}), "09-note");
  { Face f = face({}); f.board.code = 42917; shot(f, "10-code"); }
  { Face f; shot(f, "11-first"); }
  { Face f = face({}); now += 100000; shot(f, "12-asleep"); now = 1000; }
  for (auto name : {"home", "today", "light", "music", "job", "record", "devices"}) { // the board needs very roughly a hundred times as long
    Face f = face({}); f.show(name); auto from = std::chrono::steady_clock::now();
    for (int i = 0; i < 200; i++) f.fresh = true, f.draw(c, ring, now);
    printf("%s %.2f ms  ", name, std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - from).count() / 200);
  }
  puts("on this Mac");
}
