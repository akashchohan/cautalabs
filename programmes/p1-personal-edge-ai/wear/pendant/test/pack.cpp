// Sound through the packing and back: "pack in out" writes packets, "unpack in out" writes sound
#include <cstdio>
#include <cstdint>
#include "../link.h"
int main(int, char **a) {
  FILE *in = fopen(a[2], "rb"), *out = fopen(a[3], "wb"); int16_t f[FRAME]; uint8_t p[PACKET]; Packer packer;
  if (a[1][0] == 'p') while (fread(f, 2, FRAME, in) == FRAME) { packer.pack(f, p); fwrite(p, 1, PACKET, out); }
  else while (fread(p, 1, PACKET, in) == PACKET) if (Unpacker::unpack(p, f)) fwrite(f, 2, FRAME, out);
}
