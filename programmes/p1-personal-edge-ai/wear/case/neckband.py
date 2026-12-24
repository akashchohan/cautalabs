#!/usr/bin/env python3
"""Cauta neckband: holds the skin microphone and the bone pad. Uses the tools in make.py.

    python3 neckband.py        build all parts, check them, print the movement check
    python3 neckband.py cup    build only parts whose name contains "cup"

Two pieces, because the head turns and the collar does not:
  neck band   lies on the collar, open in front, carries the battery at the back (and the pendant, if wanted)
  head band   hooks over both ears, open in front, carries the sensors and turns with the head

Marks behind the numbers: published / assumed, measure / design (see make.py).
Head axes in mm: x to the side, y forward, z up. 0 is the middle between the two ear holes.
"""
import sys, time
from multiprocessing import Pool
import numpy as np
import make as m
from make import hyp, cut, both, join, melt, round_both, between, rect, block

# ---------- your body: six measurements, see README ----------
HEAD_W = 145.0        # assumed, measure: width of the head just in front of the ears
SPOT_W = 120.0        # assumed, measure: width between the two soft spots below the bone behind the ears
HEAD_BACK = 90.0      # assumed, measure: from the ear hole straight back to the spot just under the bony bump of the skull
EAR_TOP = 20.0        # assumed, measure: from the ear hole up to where the ear joins the head
SPOT = (-14.0, -32.0) # assumed, measure: soft spot from the ear hole, forward and up (so: 14 back, 32 down)
NECK = (125.0, 130.0) # assumed, measure: width and depth of the neck at the collar

# ---------- where the bone pad sits ----------
PAD = (17.0, -2.0)    # design: middle of the pad, 17 in front of the ear hole, on the jaw joint (condyle)

# ---------- pressure ----------
F_PAD, F_MIC = 0.8, 0.7   # design, in newton: about 80 g and 70 g. See README for the reasons
PETG = 2000.0         # assumed: stiffness of printed PETG in N/mm2

# ---------- bought parts ----------
BOARD = (14.0, 2.2)   # published for one round INMP441 board: diameter, thickness with the chip. Yours: measure
CONTACT = m.MIC       # assumed, measure: round contact microphone, diameter and thickness
BONE = m.BONE

# ---------- head band ----------
T, HIGH = 3.0, 6.0    # design: spring, thickness and height
STEPS, PITCH = 5, 3.0 # design: click positions 1 to 5, 3 mm apart
TILT = -6.0           # design: the band rises 6 degrees towards the back. Lower, and the neck pushes it off when you look up
BAND_AT = (-34.0, -13.0)  # design: middle of the sliding part, forward and up
FRAME_X = HEAD_W / 2 + 2.4            # design: inner face of the side frame, 2.4 off the skin
LUG = (26.0, T + .3 + 2.3)            # design: length and thickness of the sliding part
XB = FRAME_X + LUG[1] / 2             # middle of the spring at the side
S0 = BAND_AT[0] - LUG[0] / 2          # here the straight part ends and the curve begins (position 3)
FRAME = 4.0           # design: thickness of the side frame
REACH = FRAME_X - SPOT_W / 2          # how far the microphone cup stands in towards the skin

# ---------- neck band ----------
ARM_T, ARM_H = 2.6, 6.5   # design: thickness and height of the arms
TIP_X = 49.0          # design: half the distance between the two front ends. Wide open on purpose
CORD = 2.5            # assumed, measure: thickness of the cord


# ================= curves =================
def smooth(pts, n=16):                   # soft curve through points (Catmull-Rom)
    P = np.array([2 * np.array(pts[0]) - pts[1], *pts, 2 * np.array(pts[-1]) - pts[-2]], float)
    t = np.linspace(0, 1, n, endpoint=False)[:, None]
    out = [.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3)
           for a, b, c, d in zip(P, P[1:], P[2:], P[3:])]
    return np.concatenate(out + [P[-2:-1]])

def along(u, v, line):                   # distance to a curve
    best = None
    for (a, b), (c, e) in zip(line[:-1], line[1:]):
        dx, dy = c - a, e - b
        t = np.clip(((u - a) * dx + (v - b) * dy) / (dx * dx + dy * dy), 0, 1)
        d = (u - a - t * dx) ** 2 + (v - b - t * dy) ** 2
        best = d if best is None else np.minimum(best, d)
    return np.sqrt(best)

def worn_line(n=160):                    # half of the band from the back (x = 0) to the start of the straight part
    t = np.linspace(0, np.pi / 2, 2001)
    back = HEAD_BACK + 5.0 + T / 2       # design: 5 mm soft saddle between skin and band
    x, y = XB * np.sin(t) ** (2 / 2.4), S0 - (back + S0) * np.cos(t) ** (2 / 2.4)
    s = np.r_[0, np.cumsum(hyp(np.diff(x), np.diff(y)))]
    k = np.linspace(0, s[-1], n)
    return np.c_[np.interp(k, s, x), np.interp(k, s, y)]

def moment(y, pad=F_PAD, mic=F_MIC): return pad * (PAD[0] - y) + mic * (SPOT[0] - y)   # in the spring, N mm
STIFF = PETG * HIGH * T ** 3 / 12

def bent(line, extra):                   # turn each piece of a curve by the summed bend
    d = np.diff(line, axis=0)
    ds, a = hyp(d[:, 0], d[:, 1]), np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
    mid = (line[1:] + line[:-1]) / 2
    a = a + np.cumsum(extra(mid[:, 1]) * ds)
    p = line[0] + np.r_[[[0, 0]], np.cumsum(np.c_[np.cos(a), np.sin(a)] * ds[:, None], 0)]
    return p, a[-1]

WORN = worn_line()
FREE, TOE = bent(WORN, lambda y: moment(y) / STIFF)      # printed shape: bent further in, so that it presses when worn
TOE_DIR = np.array([np.cos(TOE), np.sin(TOE)])
STRAIGHT = LUG[0] - 2.3 - 2 * PITCH       # straight end: fills the tunnel in position 5



# ================= head band =================
DIGIT = {1: 'bc', 2: 'abged', 3: 'abgcd', 4: 'fgbc', 5: 'afgcd'}
SEG = {'a': ((0, 2), (1, 2)), 'b': ((1, 2), (1, 1)), 'c': ((1, 1), (1, 0)), 'd': ((0, 0), (1, 0)),
       'e': ((0, 1), (0, 0)), 'f': ((0, 2), (0, 1)), 'g': ((0, 1), (1, 1))}
TOOTH = 5.0           # design: tooth of the finger, distance from the rear end of the sliding part

def head_band(x, y, z):                  # x to the side, y forward, z height. Lies flat on the printer
    a = np.abs(x)
    p = FREE[-1]
    s = (a - p[0]) * TOE_DIR[0] + (y - p[1]) * TOE_DIR[1]                 # along the straight end
    n = -(a - p[0]) * TOE_DIR[1] + (y - p[1]) * TOE_DIR[0]                # across it, + is towards the head
    line = np.concatenate([FREE[:-1:3], [p, p + TOE_DIR * (STRAIGHT - T / 2)]])
    d = round_both(along(a, y, line) - T / 2, between(z, 0, HIGH), 0.7)
    k = np.clip(np.round((s - TOOTH) / PITCH), -2, 2)                    # notches on the upper edge
    d = cut(d, both(HIGH - .8 - z + .8 * np.abs(s - TOOTH - k * PITCH), -s - 5))
    read = np.where(x > 0, 1, -1) * 1.0                                   # so that both sides read from left to right
    for i, segs in DIGIT.items():                                        # position number, on the outer face
        u, v = read * (s - (3 - i) * PITCH + 1.6) + .55, z - 1.7         # the number just visible behind the frame counts
        for q in segs:
            (u0, v0), (u1, v1) = SEG[q]
            du, dv = 1.1 * (u1 - u0), 1.3 * (v1 - v0)
            t = np.clip(((u - 1.1 * u0) * du + (v - 1.3 * v0) * dv) / (du * du + dv * dv), 0, 1)
            d = cut(d, both(hyp(u - 1.1 * u0 - t * du, v - 1.3 * v0 - t * dv) - .27, np.abs(n + T / 2) - .4))
    return d

RB = 1 / np.polyfit(*FREE[:20].T, 2)[0] / 2                              # radius of the free band at the very back
def nape_saddle(x, y, z):                # soft, slides over the middle of the band. y forward (skin side), z height
    n = RB - hyp(x, y - (FREE[0, 1] + RB))                               # 0 in the middle of the band, + towards the skin
    a = np.abs(x)
    body = round_both(rect(x, n - .6, 14, T / 2 + 1.9, 2.0), between(z, -1.4, HIGH + 1.4), 1.0)
    bump = np.sqrt((a - 8.5) ** 2 + (n - 1.0) ** 2 + ((z - HIGH / 2) * .8) ** 2) - (T / 2 + 5.0 - 1.0)
    d = melt(body, both(bump, between(z, -1.4, HIGH + 1.4)), 2.5)
    d = melt(d, both(hyp(x, n + T / 2 + 1.1) - 1.2, between(z, -1.4, HIGH + 1.4)), 1.0)       # ridge: feel the middle with a finger
    d = cut(d, both(np.abs(n) - T / 2 - .1, between(z, -.1, HIGH + .1)))
    return cut(both(d, between(z, -1.4, HIGH + 1.4)), hyp(x, n - T / 2 - .2) - 1.3)                          # wires leave downwards in the middle


# ================= side frame =================
# u forward, v up, w outwards from the head. Same part for both ears, mirrored
HOOK = smooth([(PAD[0] - 1, PAD[1] + 13), (13, EAR_TOP + .5), (5, EAR_TOP + 5.4), (-6, EAR_TOP + 5), (-15.5, EAR_TOP - 2.5),
               (-20, 5), (-21.5, -8), (-20.5, -20), (SPOT[0] - 1.5, SPOT[1] + 5), (SPOT[0], SPOT[1] - 5)], 8)
HOLES = [(SPOT[0] - 1.0 + .3 * k, SPOT[1] - 5 * k) for k in (-1, 0, 1)]  # design: three places for the cup, 5 mm apart
SLEEVE = (BONE[0] + 2.6, BONE[1] + 2.6)  # design: soft sleeve around the transducer

def lug_axes(u, v):
    c, s = np.cos(np.radians(TILT)), np.sin(np.radians(TILT))
    a, b = u - BAND_AT[0], v - BAND_AT[1]
    return a * c + b * s, b * c - a * s                                  # along the band (+ forward), across (+ up)

def side_frame(u, v, w):
    a, b = lug_axes(u, v)
    L, half = LUG[0] / 2, HIGH / 2 + .15
    d = round_both(along(u, v, HOOK) - 1.9, between(w, 0, FRAME), 1.2)
    d = melt(d, round_both(along(u, v, np.array(HOLES)) - 3.9, between(w, 0, 3.0), .8), 2.0)
    ring = rect(u - PAD[0], v - PAD[1], SLEEVE[0] / 2 + .1, SLEEVE[1] / 2 + .1, 3.0)
    d = melt(d, round_both(ring - 1.6, between(w, 0, FRAME), .8), 2.0)
    thick = between(w, 0, LUG[1])
    d = cut(d, both(half - b, b - half - 5, L - 4.5 - a - 9, a - (L - 4.5)))               # room for the finger
    d = join(d, both(round_both(rect(a, b, L, half + 1.6, 1.5), thick, .8), b - half))      # sliding part
    d = join(d, both(rect(a, b - half - 1.25, L, .8, .4), thick),                          # finger
             both(between(a, L - 4.5, L), between(b, half - 1, half + 2.05), thick))       # and its root
    d = cut(d, both(between(a, -L - 1, L - 1.6), np.abs(b) - half, between(w, 1.15, 1.45 + T)))            # tunnel, closed in front
    d = cut(d, both(np.abs(a + L - TOOTH) - 1.6, half - 1.2 - b, b - half - .45))          # window around the tooth
    d = join(d, both(half - .75 + .8 * np.abs(a + L - TOOTH) - b, b - half - 1, thick))    # tooth
    return cut(np.maximum(d, -w), ring, *(hyp(u - p, v - q) - 1.7 for p, q in HOLES))


# ================= soft parts =================
CUP_R = BOARD[0] / 2 + .1 + 1.5
BEND = (1.3, 4.5)                        # design: thin neck of the cup, radius and length. It lets the cup tilt
def cup(x, y, z, r_in, top):
    """Soft cup. z = 0 is the skin, + is outwards. A barb holds it in the frame."""
    q = hyp(x, y)
    d = round_both(q - (r_in + 1.5), between(z, 0, top), 1.0)
    d = melt(d, both(q - BEND[0], between(z, top - .5, REACH)), 1.0)
    foot = round_both(q - 3.6, between(z, top + BEND[1], REACH), .5)                       # rests on the inner face of the frame
    pin = both(q - 1.6, between(z, REACH - .5, REACH + 6))
    barb = both(q - 2.4 + .55 * np.maximum(z - REACH - 3.7, 0), between(z, REACH + 3.2, REACH + 6))
    return join(d, foot, pin, barb), q

def mic_cup(x, y, z):                    # INMP441 board over a small closed air space ("bell")
    r, z0 = BOARD[0] / 2 + .1, 2.6
    d, q = cup(x, y, z, r, z0 + BOARD[1] + 1.3)
    bell = both(q - (r - .8 - 2.4 * np.clip(z, 0, 1.6)), between(z, -1, 1.7))              # open to the skin, narrows to the sound hole
    seat = both(join(q - r, both(np.abs(y) - r + .3, between(-x, 0, 20))), between(z, z0, z0 + BOARD[1] + .1))
    return cut(d, bell, both(q - 1.3, between(z, 1, 3)), seat)                             # the board slides in from the side

def mic_cup_contact(x, y, z):            # round contact microphone, touches the skin itself
    r, top = CONTACT[0] / 2 + .05, CONTACT[1] - .4
    d, q = cup(x, y, z, r, top + 1.2)
    return cut(d, both(q - r, between(z, -1, top)), both(np.abs(y) - 1.1, -x, between(z, top - 1.5, top + .01)))

def bone_sleeve(x, y, z):                # z = 0 outer face, skin side at SLEEVE_T
    outer = rect(x, y, SLEEVE[0] / 2, SLEEVE[1] / 2, 2.9)
    d = round_both(outer, between(z, 0, SLEEVE_T), .6)
    d = join(d, round_both(outer - 1.3, between(z, SLEEVE_T - 2.0, SLEEVE_T), .6), round_both(outer - .5, between(z, SLEEVE_T - 2.0 - FRAME - 1.5, SLEEVE_T - 2.0 - FRAME - .2), .4))
    d = cut(d, both(rect(x, y, BONE[0] / 2 + .1, BONE[1] / 2 + .1, .6), 1.0 - z))
    return cut(d, both(np.abs(x) - 1.2, z - 2.4, BONE[1] / 2 - .5 - y))   # wire, out at the top
SLEEVE_T = 1.0 + BONE[2] - .4            # the transducer stands 0.4 proud

def blank_pad(x, y, z):                  # same outside, closed: for the ear without transducer
    outer = rect(x, y, SLEEVE[0] / 2, SLEEVE[1] / 2, 2.9)
    d = round_both(outer, between(z, SLEEVE_T - 2.0 - FRAME - 1.6, SLEEVE_T + .4), .6)
    d = join(d, round_both(outer - 1.3, between(z, SLEEVE_T - 2.0, SLEEVE_T + .4), .8), round_both(outer - .5, between(z, SLEEVE_T - 2.0 - FRAME - 1.5, SLEEVE_T - 2.0 - FRAME - .2), .4))
    return cut(d, both(rect(x, y, BONE[0] / 2 - 1, BONE[1] / 2 - 1, 2.0), z - (SLEEVE_T - 1.6)))


# ================= neck band =================
# axes of the neck piece in make.py: x along the neck, y up, z away from the skin. The arms lie at the upper edge
def arm_line():
    R = m.NAPE_R + 4.1
    a = np.arcsin(np.array([24.0, 30.0]) / R)
    start = [(R * np.sin(t), R * np.cos(t) - m.NAPE_R) for t in a]
    W, D = NECK[0] / 2 + 3 + ARM_T / 2, NECK[1]
    return smooth(start + [(W * .80, -.17 * D), (W, -.47 * D), (W * .93, -.74 * D), (TIP_X, -D + 6)], 14)
ARM = arm_line()

def neck_band(x, y, z):
    a, w = np.abs(x), m.w_(x, z)
    d = m.back_body(x, y, z)
    line = along(a, z, ARM)
    arm = round_both(line - ARM_T / 2, between(y, m.B_B - ARM_H, m.B_B), .8)
    tx, tz = ARM[-1]
    q = hyp(a - tx, z - tz)
    arm = melt(arm, round_both(q - (CORD / 2 + 2.3), between(y, m.B_B - ARM_H, m.B_B), .8), 2.0)
    d = melt(d, arm, 4.0)
    d = both(d, join(m.B_SPLIT - w, m.B_A + .3 - a), between(y, -m.B_B, m.B_B))
    dx, dz = ARM[-1] - ARM[-3]; g = np.hypot(dx, dz); dx, dz = dx / g, dz / g
    out, across = (a - tx) * dx + (z - tz) * dz, (a - tx) * dz - (z - tz) * dx
    d = cut(d, q - (CORD / 2 + .15), both(np.abs(across) - (CORD / 2 - .35), -out))        # open eye: the cord jumps out when pulled forward
    return cut(d, m.back_room(x, y, z), m.back_holes(x, y, z), m.snap(x, y, z, .6))


FX = (HOOK[:, 0].min() - 3, HOOK[:, 1].min() - 5)
LO = FREE[-1] + TOE_DIR * STRAIGHT
NAME = {
    'neck_band': (neck_band, (-NECK[0] / 2 - 7, -m.B_B, -NECK[1] - 2), (NECK[0] / 2 + 7, m.B_B, m.B_TOP), .52, m.EDGE),
    'head_band': (head_band, (-FREE[:, 0].max() - 3, FREE[0, 1] - 3, 0), (FREE[:, 0].max() + 3, LO[1] + 2, HIGH), .29, m.KEEP),
    'side_frame': (side_frame, (-52, SPOT[1] - 11, 0), (PAD[0] + 12, EAR_TOP + 9, LUG[1]), .25, m.KEEP),
    'mic_cup': (mic_cup, (-CUP_R - 1, -CUP_R - 1, 0), (CUP_R + 1, CUP_R + 1, REACH + 6), .2, m.KEEP),
    'mic_cup_contact': (mic_cup_contact, (-8, -8, 0), (8, 8, REACH + 6), .18, m.KEEP),
    'bone_sleeve': (bone_sleeve, (-11, -15, 0), (11, 15, SLEEVE_T), .22, m.KEEP),
    'blank_pad': (blank_pad, (-11, -15, 1), (11, 15, SLEEVE_T + .4), .22, m.FLIP),
    'nape_saddle': (nape_saddle, (-15, FREE[0, 1] - 5, -1.5), (15, FREE[0, 1] + 14, HIGH + 1.5), .22, m.KEEP),
}
m.PARTS.update(NAME)


# ================= plain head and neck, for the check and the picture =================
def egg(x, y, z, c, s):                  # ellipsoid, roughly a distance
    k = np.sqrt(sum(((q - a) / b) ** 2 for q, a, b in zip((x, y, z), c, s)))
    g = np.sqrt(sum(((q - a) / b ** 2) ** 2 for q, a, b in zip((x, y, z), c, s))) + 1e-9
    return k * (k - 1) / g

def head(x, y, z):                       # skin of a plain head, fitted to the measurements above
    a = np.abs(x)
    side = HEAD_W / 2
    d = egg(x, y, z, (0, 0, 42), (side + 3, 98, 88))                                     # skull
    d = melt(d, egg(x, y, z, (0, -34, 2), (side - 14, 56, 44)), 12)                      # back of the skull
    d = melt(d, egg(x, y, z, (0, 34, -22), (side - 6, 58, 70)), 30)                      # face
    d = melt(d, egg(a, y, z, (side - 26, 14, -6), (26, 30, 26)), 14)                     # in front of the ear
    return melt(d, egg(x, y, z, (0, 80, -84), (22, 17, 15)), 26)                         # chin

LOW = np.array([0, -47.0, -116.0])       # assumed: lower turning point of the neck (C7), seen from the ear holes
UP = np.array([0, -5.0, -25.0])          # assumed: upper turning point, just under the skull
AXIS = (UP - LOW) / np.linalg.norm(UP - LOW)

def rot(axis, deg):
    k, t = np.asarray(axis, float), np.radians(deg)
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K

def pose(turn=0, up=0, side=0):          # moves points of the head. Looking up and tilting: half below, half above
    half = rot([1, 0, 0], up / 2) @ rot([0, 1, 0], side / 2)
    def go(p):
        p = (p - UP) @ (half @ rot(AXIS, turn)).T + UP
        return (p - LOW) @ half.T + LOW
    return go

def neck(p, up=0, side=0):               # skin of the bent neck: a tube from the collar into the head
    half = rot([1, 0, 0], up / 2) @ rot([0, 1, 0], side / 2)
    a, b = LOW, LOW + half @ (UP - LOW)
    t = np.clip((p - a) @ (b - a) / ((b - a) @ (b - a)), -.6, 1.0)
    q = p - a - t[:, None] * (b - a)
    wide = NECK[0] / 2 - 5 * np.clip(t, 0, 1)                                            # a little slimmer above
    k = np.sqrt((q[:, 0] / wide) ** 2 + ((q ** 2).sum(1) - q[:, 0] ** 2) / (NECK[1] / 2 - 7) ** 2)
    return (k - 1) * np.sqrt((q ** 2).sum(1)) / np.maximum(k, 1e-6)

# ---------- from the axes of each part to the head ----------
S_TILT, C_TILT = np.sin(np.radians(TILT)), np.cos(np.radians(TILT))
def frame_to_head(p, side=1): return np.stack([side * (FRAME_X + p[:, 2]), p[:, 0], p[:, 1]], 1)
def cup_to_head(p, side=1, hole=1): return np.stack([side * (FRAME_X - REACH + p[:, 2]), HOLES[hole][0] + p[:, 1], HOLES[hole][1] - p[:, 0]], 1)
def sleeve_to_head(p, side=1): return np.stack([side * (HEAD_W / 2 + SLEEVE_T + .4 - p[:, 2]), PAD[0] + p[:, 0], PAD[1] + p[:, 1]], 1)
def band_to_head(p):                     # flat band, tilted by TILT around the sliding part
    a, b = p[:, 1] - BAND_AT[0], p[:, 2] - HIGH / 2
    return np.stack([p[:, 0], BAND_AT[0] + a * C_TILT - b * S_TILT, BAND_AT[1] + a * S_TILT + b * C_TILT], 1)
def collar_to_head(p):                   # neck piece axes to the resting head: the band lies square to the neck
    back = np.array([0, -AXIS[2], AXIS[1]])
    top = LOW + back * (NECK[1] / 2 + 2) + AXIS * 4
    return top + np.stack([p[:, 0]] * 3, 1) * [1, 0, 0] + (p[:, 1] - m.B_B)[:, None] * AXIS + p[:, 2:3] * back

def unbend(p):                           # printed shape of the head band to the worn shape
    a, side = np.abs(p[:, 0]), np.where(p[:, 0] < 0, -1, 1)
    seg = np.diff(FREE, axis=0); L = hyp(*seg.T); u = seg / L[:, None]
    u2 = np.diff(WORN, axis=0); u2 /= hyp(*u2.T)[:, None]
    q = np.stack([a, p[:, 1]], 1)
    s = (q - FREE[-1]) @ TOE_DIR
    near = np.array([np.argmin((((FREE[:-1] + FREE[1:]) / 2 - r) ** 2).sum(1)) for r in q])
    d = q - FREE[near]
    t, n = (d * u[near]).sum(1), d[:, 0] * -u[near][:, 1] + d[:, 1] * u[near][:, 0]
    w = WORN[near] + t[:, None] * u2[near] + n[:, None] * np.stack([-u2[near][:, 1], u2[near][:, 0]], 1)
    end = s > 0
    d = q - FREE[-1]
    n = -d[:, 0] * TOE_DIR[1] + d[:, 1] * TOE_DIR[0]
    w[end] = WORN[-1] + np.stack([-n[end], s[end]], 1)
    return np.stack([w[:, 0] * side, w[:, 1], p[:, 2]], 1)

def spring():
    """Forces of the head band, from the bending of a thin beam."""
    mid, ds = (WORN[1:] + WORN[:-1]) / 2, hyp(*np.diff(WORN, axis=0).T)
    y = mid[:, 1]
    lever = PAD[0] - y
    soft = (lever ** 2 * ds).sum() / STIFF                                               # mm at the pad for each newton
    give = lambda pad, mic: (moment(y, pad, mic) * lever * ds).sum() / STIFF
    print('Head band (stiffness of the plastic is assumed)')
    print(f'  printed {2 * FREE[-1, 0]:.0f} mm between the ends of the curve, worn {2 * WORN[-1, 0]:.0f}')
    top = np.abs(moment(y)).max() * T / 2 / STIFF * 100
    print(f'  stretch of the plastic when worn {top:.2f} %, when pulled 15 mm wider on each side {top + 15 / soft * lever.max() * T / 2 / STIFF * 100:.2f} %')
    print(f'  pads: bone {F_PAD:.1f} N on {BONE[0] * BONE[1]:.0f} mm2 = {F_PAD / BONE[0] / BONE[1] * 1000:.1f} kPa, cup {F_MIC:.1f} N on {np.pi * CUP_R ** 2:.0f} mm2 = {F_MIC / np.pi / CUP_R ** 2 * 1000:.1f} kPa')
    roll = F_PAD * (PAD[1] - BAND_AT[1]) + F_MIC * (SPOT[1] - BAND_AT[1])
    print(f'  force changes by {5 / soft:.2f} N if the head is 10 mm wider than measured; twist left over at the band {roll:.1f} N mm')
    bend = 40 * np.pi * BEND[0] ** 4 / 4 / BEND[1] * np.pi / 180                         # assumed: TPU 40 N/mm2
    print(f'  cup tilts by itself up to about {F_MIC * (CUP_R - 1) / bend:.0f} degrees')
    a = ARM[14:]; mid, ds = (a[1:] + a[:-1]) / 2, hyp(*np.diff(a, axis=0).T)
    lever = mid[:, 1] - a[-1, 1]; I = PETG * ARM_H * ARM_T ** 3 / 12
    k = I / (lever ** 2 * ds).sum()
    open_ = NECK[0] / 2 - (TIP_X - CORD / 2 - 2.3)
    print(f'Neck band: free opening in front {2 * (TIP_X - CORD / 2 - 2.3):.0f} mm. Each side gives way {open_:.0f} mm when it is pulled off: {k * open_:.1f} N at each tip, stretch {k * open_ * lever.max() * ARM_T / 2 / I * 100:.2f} %')

def fits():
    print('Smallest distance to the print in mm (below 0 = collision):')
    f, lo, hi = NAME['head_band'][:3]
    g = m.points(20, hi[0], -60, hi[1], 0, HIGH, .4)
    k = f(*g) < 0
    q = np.stack([a[k] for a in g], 1)
    s, n = (q[:, :2] - FREE[-1]) @ TOE_DIR, (q[:, :2] - FREE[-1]) @ [-TOE_DIR[1], TOE_DIR[0]]
    for pos in range(1, STEPS + 1):
        a = s - LUG[0] / 2 + (pos - 3) * PITCH
        c, t = np.cos(np.radians(TILT)), np.sin(np.radians(TILT))
        b, w, k = q[:, 2] - HIGH / 2, LUG[1] / 2 - n, a > -LUG[0] / 2 - 1
        d = side_frame((BAND_AT[0] + a * c - b * t)[k], (BAND_AT[1] + a * t + b * c)[k], w[k])
        print(f'  band in the side frame, position {pos}: {d.min():.2f}, {LUG[0] / 2 + a.max():.0f} mm inside')
    r = BOARD[0] / 2
    print(f'  board in the cup {mic_cup(*m.disc(0, 0, r, 2.65, 2.6 + BOARD[1])).min():.2f}')
    print(f'  transducer in its sleeve {bone_sleeve(*m.points(-BONE[0] / 2, BONE[0] / 2, -BONE[1] / 2 + .6, BONE[1] / 2 - .6, 1.5, SLEEVE_T)).min():.2f}')
    L = m.BAT[0] / 2 + m.BAT_TAIL / 2
    both_ = lambda x, y, z: join(neck_band(x, y, z), m.back_base(x, y, z))
    print(f'  battery in the neck band {both_(*m.points(-L, L, -m.BAT[1] / 2, m.BAT[1] / 2, m.FLOOR + .5, m.FLOOR + m.BAT[2])).min():.2f}')
    print(f'  soft base against neck band {both(*(h(*m.points(-m.B_A, m.B_A, -m.B_B, m.B_B, -5, 6, .3)) for h in (neck_band, m.back_base))).min():.2f}')

def moves():
    """Head movements with the plain head: what stays free, and why the sensors cannot sit on the collar."""
    def skin(name, h=1.6):               # some points on the surface of a part
        f, lo, hi = m.PARTS[name][:3]
        g = m.points(lo[0], hi[0], lo[1], hi[1], lo[2], hi[2], h)
        k = np.abs(f(*g)) < h * .75
        return np.stack([a[k] for a in g], 1)
    band = band_to_head(unbend(np.concatenate([skin('head_band'), skin('nape_saddle')])))
    sides = np.concatenate([frame_to_head(skin('side_frame'), s) for s in (1, -1)] + [cup_to_head(skin('mic_cup'), s) for s in (1, -1)])
    collar = collar_to_head(np.concatenate([skin('neck_band', 2.0), skin('back_base', 2.0)]))
    from_head = lambda p: head(*p.T)
    print('Head band on the plain head, skin gap in mm (below 0: presses in)')
    print(f'  band and saddle {from_head(band).min():.1f}, saddle alone {from_head(band_to_head(unbend(skin("nape_saddle")))).min():.1f}')
    jaw = m.points(-60, 60, -20, 100, -100, -40, 3.0)
    jaw = np.stack([a[np.abs(head(*jaw)) < 2] for a in jaw], 1)
    def gap(a, b):
        return min(np.sqrt(((a[i:i + 400, None] - b[None]) ** 2).sum(2)).min() for i in range(0, len(a), 400))
    A, B, C, J = band[::3], sides[::4], collar[::4], jaw[::2]
    spot = np.array([[SPOT_W / 2, *SPOT], [HEAD_W / 2, *PAD]])
    tail, plug = np.array([[0, band[:, 1].min(), band[band[:, 1].argmin(), 2]]]), collar_to_head(np.array([[24.0, m.B_B, 5.0]]))
    rest = gap(tail, plug)
    print('Movement                  band to neck  band to collar  sides to collar  jaw to collar  wire longer by  spots move: soft spot, jaw joint')
    for name, q in {'rest': {}, 'turn 15': dict(turn=15), 'turn 70 left': dict(turn=70), 'turn 70 right': dict(turn=-70), 'nod 50': dict(up=-50), 'look up 45': dict(up=45), 'look up 60': dict(up=60),
                    'turn 50, look up 30': dict(turn=50, up=30), 'turn 50, nod 30': dict(turn=50, up=-30), 'tilt 35': dict(side=35)}.items():
        go = pose(**q); bend = {k: v for k, v in q.items() if k != 'turn'}
        mv = np.linalg.norm(go(spot) - spot, axis=1)
        print(f'  {name:22s} {neck(go(band), **bend).min():10.1f} {gap(go(A), C):15.1f} {gap(go(B), C):16.1f} {gap(go(J), C):14.1f} {gap(go(tail), plug) - rest:15.0f} {mv[0]:16.0f} {mv[1]:10.0f}')
    slip = np.degrees(np.arctan(3 / HEAD_BACK))
    print(f'Putting it on again: 3 mm higher or lower at the back turns the frame {slip:.1f} degrees and moves the cup {np.radians(slip) * (EAR_TOP + 4 - SPOT[1]):.1f} mm, the bone pad {np.radians(slip) * np.hypot(EAR_TOP + 4 - PAD[1], PAD[0]):.1f} mm')

if __name__ == '__main__':
    t0 = time.time()
    names = [n for n in NAME if len(sys.argv) < 2 or any(a in n for a in sys.argv[1:])]
    with Pool() as pool:
        for text in pool.imap(m.build, names): print(text, flush=True)
    if len(sys.argv) < 2: fits(); spring(); moves()
    print(f'{time.time() - t0:.0f} s')
