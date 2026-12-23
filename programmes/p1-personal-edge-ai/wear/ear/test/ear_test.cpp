// Packs a recording the way the board does. Reads and writes raw 16-bit sound; run by try.sh.
#include <cstdio>
#include <cstdlib>
#include <vector>
#include "../sound.h"

int main(int count, char **names) { // raw 16 kHz sound in, packets out, how often the clock of the array runs (1 or 3)
  const int every = atoi(names[3]);
  FILE *in = fopen(names[1], "rb"), *out = fopen(names[2], "wb");
  std::vector<int16_t> wave;
  for (int16_t value; fread(&value, 2, 1, in);) wave.push_back(value);
  const bool saves = count > 4; static Saver saver; int all = 0, sent = 0;
  Thinner thin; Packer packer; thin.begin(every);
  std::vector<int16_t> frame;
  for (size_t i = 0; i < wave.size() * every; i++) {
    const float at = float(i) / every; const size_t k = at; const float part = at - k; // the clock of the array: more values in between
    const float value = wave[k] * (1 - part) + (k + 1 < wave.size() ? wave[k + 1] : wave[k]) * part;
    int32_t small;
    if (!thin.add(int32_t(value * 65536.0f), small)) continue;
    frame.push_back(louder(small, 0));
    if (frame.size() == FRAME) { uint8_t packet[PACKET]; int loud = 0; for (int v : frame) loud = abs(v) > loud ? abs(v) : loud;
      packer.pack(frame.data(), packet); frame.clear(); all++;
      saver.add(packet, loud, saves, [&](const uint8_t *one) { fwrite(one, 1, PACKET, out); sent++; }); }
  }
  if (saves) printf("sent %d of %d packets: ", sent, all);
}
