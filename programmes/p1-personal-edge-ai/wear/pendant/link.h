// The line to Cauta: words as lines of text, sound in pieces of 20 ms between them. The same for the cable and for the air.
// Nothing here needs the board.
#pragma once
#include <functional>
#include <string>
#include "sound.h" // Packer: the same as in the Cauta Ear

// On the cable a piece of sound is two marks, 320 numbers of 16 bits and a check. Text never holds the first mark.
constexpr uint8_t MARK[2] = {0xF5, 0xAF};
constexpr int PIECE = 2 + FRAME * 2 + 1;

inline void framed(const int16_t *in, uint8_t *out) {
  out[0] = MARK[0]; out[1] = MARK[1];
  memcpy(out + 2, in, FRAME * 2);
  uint8_t check = 0;
  for (int i = 0; i < FRAME * 2; i++) check += out[2 + i];
  out[PIECE - 1] = check;
}

class Cutter {
  std::string line;
  uint8_t piece[PIECE];
  int have = 0; // of a piece of sound

public:
  std::function<void(const std::string &)> words;
  std::function<void(const int16_t *)> sound;
  void add(const uint8_t *in, size_t size) {
    for (size_t i = 0; i < size; i++) {
      const uint8_t one = in[i];
      if (have) {
        if (have == 1 && one != MARK[1]) { have = 0; continue; }
        piece[have++] = one;
        if (have < PIECE) continue;
        have = 0;
        uint8_t check = 0;
        for (int k = 2; k < PIECE - 1; k++) check += piece[k];
        int16_t frame[FRAME];
        memcpy(frame, piece + 2, sizeof frame);
        if (check == piece[PIECE - 1] && sound) sound(frame);
      } else if (one == MARK[0]) { piece[0] = one; have = 1; }
      else if (one == '\n') { if (!line.empty() && words) words(line); line.clear(); }
      else if (one != '\r' && line.size() < 12000) line += char(one);
    }
  }
};

// The counterpart of Packer
class Unpacker {
  static constexpr int8_t MOVES[8] = {-1, -1, -1, -1, 2, 4, 6, 8};

public:
  static bool unpack(const uint8_t *in, int16_t *out) { // every packet says where it begins, so none needs the one before
    int value = int16_t(in[2] | in[3] << 8), index = in[4];
    if (index > 88) return false;
    for (int i = 0; i < FRAME; i++) {
      const int code = i & 1 ? in[HEAD + i / 2] >> 4 : in[HEAD + i / 2] & 15, step = Packer::step_of(index);
      int move = step >> 3;
      if (code & 4) move += step;
      if (code & 2) move += step >> 1;
      if (code & 1) move += step >> 2;
      value += code & 8 ? -move : move;
      value = value > 32767 ? 32767 : value < -32768 ? -32768 : value;
      index += MOVES[code & 7];
      index = index < 0 ? 0 : index > 88 ? 88 : index;
      out[i] = value;
    }
    return true;
  }
};
