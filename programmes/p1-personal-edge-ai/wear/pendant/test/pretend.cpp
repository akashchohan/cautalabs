// The pendant without the pendant: the same screens and the same line, on a pretend cable. It is told what to do by lines on
// its input:  touch 233 300 | lift | key 1 | key 0 | sound file.raw (while it listens) | shot name | wait 500 | quit
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <iostream>
#include <poll.h>
#include <termios.h>
#include <unistd.h>
#include <util.h>
#include "../face.h"
#include "../link.h"
static uint16_t points[SIDE * SIDE];
int main(int, char **argv) {
  const std::string to = std::string(argv[1]) + "/";
  int line, end; char name[128];
  openpty(&line, &end, name, nullptr, nullptr);
  termios raw; tcgetattr(end, &raw); cfmakeraw(&raw); tcsetattr(end, TCSANOW, &raw);
  fcntl(line, F_SETFL, O_NONBLOCK); fcntl(0, F_SETFL, O_NONBLOCK);
  printf("PORT %s\n", name); fflush(stdout);
  auto began = std::chrono::steady_clock::now();
  auto ms = [&] { return uint32_t(std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - began).count()) + 1; };
  Canvas c{points}; static Ring ring; ring.begin(malloc); Face face; Cutter cut;
  face.board.battery = 80; face.board.card = 29000;
  auto write_ = [&](const void *what, size_t size) { for (size_t at = 0; at < size;) { const ssize_t n = write(line, (const char *)what + at, size - at); if (n > 0) at += n; else usleep(500); } };
  face.say = [&](const std::string &w) { printf("SAYS %s\n", w.c_str()); fflush(stdout); const std::string l = "> " + w + "\n"; write_(l.data(), l.size()); };
  size_t heard = 0; uint32_t cable = 0; int hushes = 0;
  cut.words = [&](const std::string &l) { cable = ms(); if (l == "hush") hushes++; else { printf("GOT %s\n", l.substr(0, 160).c_str()); fflush(stdout); face.take(l, ms()); } };
  cut.sound = [&](const int16_t *f) { heard += FRAME; float s = 0; for (int i = 0; i < FRAME; i++) s += float(f[i]) * f[i]; face.board.loud = sqrtf(s / FRAME) / 32768; };
  std::vector<int16_t> sound; size_t soundAt = 0; uint32_t next = 0, told = 0, until = 0, finger = 0; float x = 0, y = 0; std::string typed;
  for (;;) {
    const uint32_t now = ms();
    uint8_t in[4096]; ssize_t n;
    while ((n = read(line, in, sizeof in)) > 0) cut.add(in, n);
    if (finger && now - finger > 20) { finger = now; face.touch(x, y, true, now); }
    char ch;
    while (now >= until && read(0, &ch, 1) == 1) {
      if (ch != '\n') { typed += ch; continue; }
      char w[32] = "", a[200] = ""; float b = 0; sscanf(typed.c_str(), "%31s %199s %f", w, a, &b); const std::string what = w; typed.clear();
      if (what == "touch") { x = atof(a); y = b; finger = now; face.touch(x, y, true, now); }
      else if (what == "lift") { finger = 0; face.touch(x, y, false, now); }
      else if (what == "key") face.key(atoi(a), now);
      else if (what == "page") { face.show(a); face.wake(now); }
      else if (what == "sound") { sound.clear(); soundAt = 0; if (FILE *f = fopen(a, "rb")) { int16_t v; while (fread(&v, 2, 1, f) == 1) sound.push_back(v); fclose(f); } next = now; }
      else if (what == "wait") until = now + atoi(a);
      else if (what == "quit") { printf("HEARD %.1f s, hushes %d\n", heard / 16000., hushes); return 0; }
      else if (what == "shot") {
        face.fresh = true; face.draw(c, ring, now);
        FILE *f = fopen((to + a + ".ppm").c_str(), "wb"); fprintf(f, "P6 %d %d 255\n", SIDE, SIDE);
        for (auto p : points) { const uint8_t d[3] = {uint8_t(p >> 8 & 0xF8), uint8_t(p >> 3 & 0xFC), uint8_t(p << 3)}; fwrite(d, 1, 3, f); } fclose(f);
        printf("SHOT %s\n", a); fflush(stdout);
      }
    }
    while (face.talking && now >= next) {
      int16_t frame[FRAME] = {}; for (int i = 0; i < FRAME; i++) frame[i] = soundAt < sound.size() ? sound[soundAt++] : rand() % 9 - 4;
      uint8_t piece[PIECE]; framed(frame, piece); write_(piece, PIECE); next = next ? next + 20 : now + 20;
      float s = 0; for (auto v : frame) s += float(v) * v; face.board.loud = sqrtf(s / FRAME) / 32768;
    }
    if (!face.talking) next = now;
    if (now - told > 1000) { told = now; char l[160]; snprintf(l, sizeof l, "v=1 pendant battery=80 charging=0 power=1 card=29000 voice=1 link=%s parts=power,screen,touch,clock,microphones,speaker\n", cable ? "cable" : "none"); write_(l, strlen(l)); }
    face.draw(c, ring, now);
    usleep(3000);
  }
}
