// Drawing with soft edges into a picture of 466 x 466 points, 16 bits each. Nothing here needs the board.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>
#include "letters.h"

constexpr int SIDE = 466, MIDDLE = SIDE / 2;
using Colour = uint32_t; // 0xRRGGBB
constexpr Colour INK = 0xEEF3F0, SOFT = 0x93A09A, MINT = 0x5FE3A1, LIME = 0xB4F27A, TEAL = 0x12A08C, AMBER = 0xF0B46A, RED = 0xF07A6A, GLASS = 0x9FE8C8;

inline uint16_t packed(Colour c) { return (c >> 8 & 0xF800) | (c >> 5 & 0x07E0) | (c >> 3 & 0x001F); }
inline Colour mix(Colour a, Colour b, float t) {
  const int k = int(std::clamp(t, 0.f, 1.f) * 256);
  auto part = [&](int s) { const int x = a >> s & 255, y = b >> s & 255; return Colour(x + ((y - x) * k >> 8)) << s; };
  return part(16) | part(8) | part(0);
}

inline float far_off(float x, float y) { return sqrtf(x * x + y * y); } // the board does this much faster than hypotf

inline uint32_t next_letter(const char *&at) { // UTF-8
  const uint8_t first = *at++;
  if (first < 0x80) return first;
  int more = first >= 0xF0 ? 3 : first >= 0xE0 ? 2 : first >= 0xC0 ? 1 : 0;
  uint32_t code = more == 3 ? first & 7 : more == 2 ? first & 15 : first & 31;
  while (more-- > 0 && (*at & 0xC0) == 0x80) code = code << 6 | (*at++ & 63);
  return code;
}
inline const Letter *find(const Letters &set, uint32_t code) {
  const Letter *end = set.all + set.count, *it = std::lower_bound(set.all, end, code, [](const Letter &l, uint32_t c) { return l.code < c; });
  if (it != end && it->code == code) return it;
  switch (code) { // the nearest one we have
    case 0x2010: case 0x2011: case 0x2212: return find(set, '-');
    case 0xA0: case 0x202F: case 0x2009: return find(set, ' ');
    case 0x2032: return find(set, '\'');
  }
  return nullptr; // a picture sign, or a script it cannot write: left out
}
inline float width_of(const Letters &set, const char *words, const char *end = nullptr) {
  int sum = 0;
  while (*words && (!end || words < end)) if (const Letter *l = find(set, next_letter(words))) sum += l->wide;
  return sum / 16.f;
}
inline std::vector<std::string> lines_of(const Letters &set, const std::string &words, float width) {
  std::vector<std::string> out;
  std::string line;
  auto close = [&] { while (!line.empty() && line.back() == ' ') line.pop_back(); out.push_back(line); line.clear(); };
  for (size_t at = 0; at < words.size();) {
    if (words[at] == '\n') { close(); at++; continue; }
    size_t end = words.find_first_of(" \n", at);
    if (end == std::string::npos) end = words.size();
    std::string word = words.substr(at, end - at);
    if (!line.empty() && width_of(set, (line + word).c_str()) > width) close();
    while (width_of(set, word.c_str()) > width) { // a web address: cut it
      size_t fits = word.size();
      while (fits > 1 && (width_of(set, word.substr(0, fits).c_str()) > width || (fits < word.size() && (word[fits] & 0xC0) == 0x80))) fits--;
      line = word.substr(0, fits); close(); word = word.substr(fits);
    }
    line += word;
    at = end;
    if (at < words.size() && words[at] == ' ') { if (!line.empty()) line += ' '; at++; }
  }
  if (!line.empty()) close();
  return out;
}
inline std::string shortened(const Letters &set, std::string words, float width) {
  std::replace(words.begin(), words.end(), '\n', ' ');
  if (width_of(set, words.c_str()) <= width) return words;
  while (!words.empty() && width_of(set, (words + "…").c_str()) > width) {
    do words.pop_back(); while (!words.empty() && (words.back() & 0xC0) == 0x80);
    if (!words.empty() && uint8_t(words.back()) >= 0xC0) words.pop_back();
  }
  while (!words.empty() && words.back() == ' ') words.pop_back();
  return words + "…";
}

struct Canvas {
  uint16_t *points;
  int from = 0, to = SIDE;                // rows that may be painted
  int fadeTop = 0, fadeBottom = 0;        // and over how many of them words come and go
  float shift = 0;                        // everything moves sideways by this, while pages slide

  void clear() { memset(points, 0, SIDE * SIDE * 2); }
  inline void put(int x, int y, Colour c, int alpha) { // 0 to 256
    if (unsigned(x) >= SIDE || y < from || y >= to || alpha <= 0) return;
    if (fadeTop && y < from + fadeTop) alpha = alpha * (y - from) / fadeTop;
    if (fadeBottom && y >= to - fadeBottom) alpha = alpha * (to - 1 - y) / fadeBottom;
    uint16_t &p = points[y * SIDE + x];
    if (alpha >= 256) { p = packed(c); return; }
    const int r = p >> 8 & 0xF8, g = p >> 3 & 0xFC, b = p << 3 & 0xF8, k = 256 - alpha;
    p = packed(Colour(std::min(255, (r * k + int(c >> 16 & 255) * alpha + 128) >> 8)) << 16 | std::min(255, (g * k + int(c >> 8 & 255) * alpha + 128) >> 8) << 8 | std::min(255, (b * k + int(c & 255) * alpha + 128) >> 8));
  }
  // Anything whose distance to its edge is known: inside is below 0
  template <class Far> void shape(float x0, float y0, float x1, float y1, Colour c, float alpha, Far far) {
    const int a = std::max(0, int(floorf(x0 + shift)) - 1), b = std::min(SIDE - 1, int(ceilf(x1 + shift)) + 1);
    for (int y = std::max(from, int(floorf(y0)) - 1); y <= std::min(to - 1, int(ceilf(y1)) + 1); y++)
      for (int x = a; x <= b; x++) {
        const float in = .5f - far(x - shift, float(y));
        if (in > 0) put(x, y, c, int(std::min(in, 1.f) * alpha * 256));
      }
  }
  void disc(float x, float y, float r, Colour c, float alpha = 1) { shape(x - r, y - r, x + r, y + r, c, alpha, [=](float a, float b) { return far_off(a - x, b - y) - r; }); }
  void ring(float x, float y, float r, float half, Colour c, float alpha = 1) { shape(x - r - half, y - r - half, x + r + half, y + r + half, c, alpha, [=](float a, float b) { return fabsf(far_off(a - x, b - y) - r) - half; }); }
  void line(float x0, float y0, float x1, float y1, float half, Colour c, float alpha = 1) {
    const float dx = x1 - x0, dy = y1 - y0, long2 = std::max(dx * dx + dy * dy, 1e-6f);
    shape(std::min(x0, x1) - half, std::min(y0, y1) - half, std::max(x0, x1) + half, std::max(y0, y1) + half, c, alpha, [=](float a, float b) {
      const float t = std::clamp(((a - x0) * dx + (b - y0) * dy) / long2, 0.f, 1.f);
      return far_off(a - x0 - t * dx, b - y0 - t * dy) - half;
    });
  }
  // A part of a circle with round ends. Degrees, 0 is up, clockwise
  void arc(float x, float y, float r, float half, float begin, float end, Colour c, float alpha = 1) {
    if (end <= begin) return;
    const float mid = (begin + end) / 2 * float(M_PI) / 180, wide = (end - begin) / 2 * float(M_PI) / 180, sm = sinf(mid), cm = -cosf(mid), sw = sinf(wide), cw = cosf(wide);
    float x0 = 1e6, y0 = 1e6, x1 = -1e6, y1 = -1e6; // only where it is
    for (int i = 0; i <= 36; i++) {
      const float at = (begin + (end - begin) * i / 36) * float(M_PI) / 180, px = x + r * sinf(at), py = y - r * cosf(at);
      x0 = std::min(x0, px); x1 = std::max(x1, px); y0 = std::min(y0, py); y1 = std::max(y1, py);
    }
    shape(x0 - half - 1, y0 - half - 1, x1 + half + 1, y1 + half + 1, c, alpha, [=](float a, float b) {
      const float px = a - x, py = b - y, along = px * sm + py * cm, side = fabsf(px * cm - py * sm);
      const bool within = wide >= float(M_PI) || side * cw <= along * sw || (wide > float(M_PI) / 2 && !(side * cw < along * sw) && atan2f(side, along) <= wide);
      return within ? fabsf(far_off(px, py) - r) - half : far_off(side - r * sw, along - r * cw) - half;
    });
  }
  // The dial of the light, from lower left over the top to lower right: a dark track, and colours up to `end`. All in one go
  void dial(float r, float half, float end, Colour one, Colour two) {
    const int in = int((r - half - 1) * (r - half - 1)), out = int((r + half + 1) * (r + half + 1)), low = int(MIDDLE + (r + half) * .7072f) + 1;
    for (int y = std::max(from, int(MIDDLE - r - half) - 1); y <= std::min(to - 1, low); y++) {
      const int dy = y - MIDDLE, a = std::max(0, int(MIDDLE - r - half + shift) - 1), b = std::min(SIDE - 1, int(MIDDLE + r + half + shift) + 1);
      for (int x = a; x <= b; x++) {
        const float dx = x - shift - MIDDLE; const int d = int(dx * dx) + dy * dy;
        if (d < in || d > out) continue;
        const float angle = atan2f(dx, -dy) * 180 / float(M_PI), edge = std::min(1.f, half + .5f - fabsf(sqrtf(float(d)) - r));
        if (edge <= 0 || fabsf(angle) > 135) continue;
        if (angle <= end) put(x, y, mix(one, two, (angle + 135) / 270), int(edge * 256)); else put(x, y, GLASS, int(edge * 36));
      }
    }
    auto cap = [&](float at, Colour c, float alpha) { // round ends: only the half beyond the end
      const float s = sinf(at * float(M_PI) / 180), k = -cosf(at * float(M_PI) / 180), x = MIDDLE + r * s, y = MIDDLE + r * k, side = at < 0 ? 1 : -1;
      shape(x - half, y - half, x + half, y + half, c, alpha, [=](float a, float b) { return std::max(far_off(a - x, b - y) - half, ((a - x) * -k + (b - y) * s) * side); });
    };
    cap(135, GLASS, .14f); cap(-135, end > -135 ? one : GLASS, end > -135 ? 1 : .14f);
  }
  static float box(float x, float y, float cx, float cy, float w, float h, float r) {
    const float dx = fabsf(x - cx) - w / 2 + r, dy = fabsf(y - cy) - h / 2 + r;
    return dx <= 0 || dy <= 0 ? std::max(dx, dy) - r : far_off(dx, dy) - r;
  }
  void block(float cx, float cy, float w, float h, float r, Colour c, float alpha = 1) { shape(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, c, alpha, [=](float a, float b) { return box(a, b, cx, cy, w, h, r); }); }
  // A pane of glass: barely there, and brighter along its upper edge
  void glass(float cx, float cy, float w, float h, float r, Colour c = GLASS, float much = 1) {
    block(cx, cy, w, h, r, c, .10f * much);
    const int a = std::max(0, int(cx - w / 2 + shift) - 1), b = std::min(SIDE - 1, int(cx + w / 2 + shift) + 1);
    for (int y = std::max(from, int(cy - h / 2) - 1); y <= std::min(to - 1, int(cy + h / 2) + 1); y++) {
      const float high = .42f - .34f * (y - cy + h / 2) / h;
      for (int x = a; x <= b; x++) {
        const float in = 1.1f - fabsf(box(x - shift, y, cx, cy, w, h, r) + .6f);
        if (in > 0) put(x, y, c, int(std::min(in, 1.f) * high * much * 256));
      }
    }
  }
  float words(const Letters &set, float x, float base, const std::string &text, Colour c, float alpha = 1) { // base: the line they stand on
    float at = x + shift;
    for (const char *p = text.c_str(); *p;) {
      const Letter *l = find(set, next_letter(p));
      if (!l) continue;
      if (at > SIDE) break;
      const int left = int(lroundf(at)) + l->left, top = int(lroundf(base)) - l->top;
      if (left + l->w > 0 && top < to && top + l->h > from)
        for (int y = 0, n = 0; y < l->h; y++)
          for (int w = 0; w < l->w; w++, n++)
            if (const int shade = set.shades[l->at + n / 2] >> (n & 1 ? 4 : 0) & 15) put(left + w, top + y, c, int(shade * 17.07f * alpha));
      at += l->wide / 16.f;
    }
    return at - shift;
  }
  void centred(const Letters &set, float base, const std::string &text, Colour c, float alpha = 1, float x = MIDDLE) { words(set, x - width_of(set, text.c_str()) / 2, base, text, c, alpha); }
};

// Cauta's ring of three woven threads of light, along the edge of the screen. Where each point lies is worked out once.
class Ring {
  static constexpr int STEPS = 1024, REACH = 26 * 16;
  static constexpr float RADIUS = 216;
  struct Point { uint32_t at : 18, angle : 10; uint16_t far; }; // far: from the middle, in sixteenths
  Point *all; int count = 0;
  uint8_t shine[3][REACH]; // how bright a thread is at this distance from its middle
  int16_t here[3][STEPS];

public:
  static constexpr int INNER = 184;
  static constexpr size_t need() { return size_t(3.15f * (233.f * 233.f - INNER * INNER)) + 4000; }
  template <class Give> void begin(Give give) { // give: memory for so many bytes
    all = (Point *)give(need() * sizeof(Point));
    for (int y = 0; y < SIDE; y++) for (int x = 0; x < SIDE; x++) {
      const float dx = x - MIDDLE + .5f, dy = y - MIDDLE + .5f, far = far_off(dx, dy);
      if (far < INNER || far > 233.5f || count >= int(need())) continue;
      all[count++] = {uint32_t(y * SIDE + x), uint32_t(lroundf((atan2f(dy, dx) / (2 * float(M_PI)) + 1) * STEPS)) % STEPS, uint16_t(far * 16)};
    }
    const float wide[3] = {3.1f, 2.5f, 1.1f}, glow[3] = {.30f, .26f, .10f};
    for (int n = 0; n < 3; n++) for (int i = 0; i < REACH; i++) {
      const float d = i / 16.f, body = std::clamp(wide[n] + .5f - d, 0.f, 1.f), halo = glow[n] * expf(-std::max(0.f, d - wide[n]) / (n == 2 ? 2.f : 5.5f));
      shine[n][i] = uint8_t(255 * std::max(body, halo) * (i >= REACH - 64 ? (REACH - i) / 64.f : 1.f));
    }
  }
  // time in seconds, deep: how far the threads swing (0 to 1), strong: how bright, sweep: 0 even light, 1 a light that runs around
  void draw(uint16_t *points, float time, float deep, float strong, float sweep, Colour one = MINT, Colour two = LIME, Colour three = 0xFFFFFF) {
    const float swing = 13 * deep + 2.5f;
    uint16_t light[STEPS];
    for (int a = 0; a < STEPS; a++) {
      const float at = a * 2 * float(M_PI) / STEPS;
      for (int n = 0; n < 3; n++) {
        const float phase = n == 0 ? 0 : n == 1 ? 1.9f : 3.9f, way = n == 1 ? -1 : 1;
        here[n][a] = int16_t(16 * (RADIUS + swing * sinf(3 * at + phase + time * way) * (.6f + .4f * cosf(at - phase + time * .6f))));
      }
      const float run = .5f + .5f * cosf(at - time * 1.7f), calm = .78f + .22f * cosf(at + .8f);
      light[a] = uint16_t(256 * strong * (calm * (1 - sweep) + sweep * (.16f + .95f * run * run * run)));
    }
    int part[3][3];
    const Colour tint[3] = {one, two, three};
    for (int n = 0; n < 3; n++) for (int k = 0; k < 3; k++) part[n][k] = tint[n] >> (16 - 8 * k) & 255;
    for (int i = 0; i < count; i++) {
      const Point p = all[i];
      int r = 0, g = 0, b = 0;
      for (int n = 0; n < 3; n++) {
        const int off = abs(int(p.far) - here[n][p.angle]);
        if (off >= REACH) continue;
        const int s = shine[n][off];
        r += s * part[n][0]; g += s * part[n][1]; b += s * part[n][2];
      }
      if (!(r | g | b)) continue;
      const int much = light[p.angle];
      uint16_t &dot = points[p.at];
      r = std::min(255, (r >> 8) * much >> 8) + (dot >> 8 & 0xF8); g = std::min(255, (g >> 8) * much >> 8) + (dot >> 3 & 0xFC); b = std::min(255, (b >> 8) * much >> 8) + (dot << 3 & 0xF8);
      dot = (std::min(r, 255) >> 3) << 11 | (std::min(g, 255) >> 2) << 5 | std::min(b, 255) >> 3;
    }
  }
};
