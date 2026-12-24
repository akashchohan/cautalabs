// Sound for the air: from the array's 32-bit stereo to 16,000 whole numbers a second, packed four to one.
// Nothing here needs the board, so test/ear_test.cpp tries it on the Mac.
#pragma once
#include <cmath>
#include <cstdint>
#include <cstring>

constexpr int RATE = 16000, FRAME = 320, HEAD = 5, PACKET = HEAD + FRAME / 2; // 20 ms: 165 bytes

// The array's clock runs at 16,000 or 48,000, depending on its own program. This keeps every third value, after a filter
// that takes out what would turn into whistling.
class Thinner {
  static constexpr int TAPS = 48;
  float weights[TAPS], past[TAPS] = {};
  int every = 1, at = 0, count = 0;

public:
  void begin(int keepEvery) {
    every = keepEvery; at = count = 0;
    memset(past, 0, sizeof past);
    float sum = 0;
    for (int i = 0; i < TAPS; i++) {
      const float x = i - (TAPS - 1) / 2.0f, cut = 0.9f / every;
      const float wave = sinf(float(M_PI) * cut * x) / (float(M_PI) * x); // x is never 0: the number of taps is even
      weights[i] = wave * (0.54f - 0.46f * cosf(2 * float(M_PI) * i / (TAPS - 1)));
      sum += weights[i];
    }
    for (float &w : weights) w /= sum;
  }
  bool add(int32_t in, int32_t &out) {
    if (every == 1) { out = in; return true; }
    past[at] = in; at = (at + 1) % TAPS;
    if (++count < every) return false;
    count = 0;
    float sum = 0;
    for (int i = 0; i < TAPS; i++) sum += weights[i] * past[(at + i) % TAPS];
    out = sum; return true;
  }
};

inline int16_t louder(int32_t value, int steps) { // 32 bits to 16, each step twice as loud, and never over the edge
  const int64_t much = (int64_t(value) << steps) >> 16;
  return much > 32767 ? 32767 : much < -32768 ? -32768 : much;
}

// IMA ADPCM: each value becomes the step from the one before, in 4 bits. Every packet begins with where it stands, so a lost
// one costs 20 ms and nothing else: number (2 bytes), value (2 bytes), step (1 byte), then the halves, the lower one first.
class Packer {
  static constexpr int8_t MOVES[8] = {-1, -1, -1, -1, 2, 4, 6, 8};
  static constexpr int16_t STEPS[89] = {
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767};
  int value = 0, index = 0;
  uint16_t number = 0;

public:
  static int step_of(int index) { return STEPS[index]; } // also for unpacking
  void pack(const int16_t *in, uint8_t *out) {
    out[0] = number; out[1] = number >> 8; number++;
    out[2] = value; out[3] = value >> 8; out[4] = index;
    for (int i = 0; i < FRAME; i++) {
      int step = STEPS[index], gap = in[i] - value, code = 0, move = step >> 3;
      if (gap < 0) { code = 8; gap = -gap; }
      if (gap >= step) { code |= 4; gap -= step; move += step; }
      if (gap >= step >> 1) { code |= 2; gap -= step >> 1; move += step >> 1; }
      if (gap >= step >> 2) { code |= 1; move += step >> 2; }
      value += code & 8 ? -move : move;
      value = value > 32767 ? 32767 : value < -32768 ? -32768 : value;
      index += MOVES[code & 7];
      index = index < 0 ? 0 : index > 88 ? 88 : index;
      uint8_t &place = out[HEAD + i / 2];
      place = i & 1 ? place | code << 4 : code;
    }
  }
};

// While Cauta only waits for its name: in a quiet room one packet in fifteen goes out, a sign of life. When somebody speaks,
// the 0.3 seconds before go first, so no word loses its beginning. The app fills the holes with silence, by the numbers.
class Saver {
  static constexpr int KEPT = 15;
  uint8_t kept[KEPT][PACKET];
  int have = 0, first = 0, since = 0, quiet = 0;
  float floor = 100;
  bool flows = true;

public:
  template <typename Send> void add(const uint8_t *packet, int loud, bool saves, Send send) {
    floor += (loud - floor) * (loud < floor ? .3f : .004f);
    const bool speech = loud > (floor * 2.5f > 150 ? floor * 2.5f : 150);
    quiet = speech ? 0 : quiet + 1;
    if (!flows && (speech || !saves)) {
      for (; have; have--, first = (first + 1) % KEPT) send(kept[first]);
      flows = true;
    }
    if (saves && quiet > 75) flows = false; // 1.5 seconds
    if (flows) { send(packet); since = 0; return; }
    if (have == KEPT) { first = (first + 1) % KEPT; have--; }
    memcpy(kept[(first + have) % KEPT], packet, PACKET); have++;
    if (++since >= KEPT) { since = 0; send(kept[first]); first = (first + 1) % KEPT; have--; }
  }
};
