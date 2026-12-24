#!/usr/bin/env python3
"""Cauta necklace: printable parts, first version. Needs Python 3 and numpy only.

    python3 make.py            build all parts, check them, write the STL files
    python3 make.py ear lid    build only parts whose name contains "ear" or "lid"

Each part is a signed distance function: negative inside, positive outside, in mm.
Change a number in the first block, run again, print again.

Where a number comes from:
  published            written on the maker's page or drawing
  read from drawing    measured by eye in the maker's picture (error about 0.3 mm)
  assumed, measure     our guess: check it with a caliper before printing
  design               our own choice

Pendant axes: seen from the BACK of the board, x right (USB-C side), y up,
z from the front of the glass (0) towards the wearer.
"""
import heapq, sys, time
from multiprocessing import Pool
from pathlib import Path
import numpy as np

HERE = Path(__file__).parent

# ---------- walls: what an 0.4 mm nozzle still prints well ----------
SIDE = 1.2            # design: side walls, three lines of 0.4 mm
FACE = 1.0            # design: flat faces, six layers of 0.16 mm
THIN = 0.6            # design: small spots only, four layers, printed flat on the bed
GAP = 0.25            # design: clearance around the board
DETAIL = 0.05         # design: how far (mm) the smaller mesh may move away from the exact shape

# ---------- board: Waveshare ESP32-S3-Touch-AMOLED-1.75 ----------
GLASS_R = 48.96 / 2   # published
GLASS_BACK = 1.10     # published: back of the glass edge
PCB_R = 46.0 / 2      # published
PCB_BACK = 6.90       # published
POST_END = 10.40      # published: end of the three M2 brass posts
POSTS = [(0, 20.5), (-13.75, -14.7), (13.75, -14.7)]   # published
POST_R = 1.8          # read from drawing
CHIPS = 8.2           # read from drawing: top of the flat chips
USB_X = 23.80         # published: how far the USB-C shell sticks out
USB_Z = 8.4           # read from drawing: middle of the USB-C port
BTN_ANGLE = (146, 214)  # published: PWR and BOOT, 34 degrees above and below the middle
BTN_R = 23.0          # read from drawing: tip of the button
BTN_Z = 7.8           # read from drawing: middle of the button
MIC_ANGLE = (30, -36) # read from drawing: MIC1 and MIC2
CONN_TOP = 11.7       # read from drawing: top of the SPK and BAT sockets
HEADER_TOP = 12.4     # read from drawing: top of the 8-pin socket. THIS SETS THE THICKNESS
USB_PLUG = (12.0, 6.4)   # assumed, measure: plastic body of your USB-C plug
PLUGGED = False       # design: False = battery wires soldered to the pins of the BAT socket, True = plug used
PLUG_TOP = 14.0       # assumed, measure: top of a plugged-in plug with its wire bent flat

# ---------- vibration motor, in a pocket on the back lid ----------
MOTOR = (10.0, 10.0, 3.0)  # assumed, measure: length, width, thickness with its tape
MOTOR_CORNER = 5.0    # assumed, measure: corner radius. Half the width gives a round pocket
MOTOR_AT = (0.5, 1.0) # design: over the flat chips

# ---------- pendant case ----------
R_OUT = GLASS_R + GAP + SIDE
RIM_Z = 0.3           # design: the glass stands 0.3 mm proud of the rim
LEDGE_Z = 1.5         # design: glass edge plus 0.4 mm pressed foam ring
SPLIT_Z = 10.8        # design: where shell and lid meet
LID_IN = max(HEADER_TOP + 0.2 - (FACE - THIN), CONN_TOP + 0.2, PLUG_TOP + 0.1 if PLUGGED else 0)
BACK_Z = LID_IN + FACE
CORD_ANGLE = (77.5, 102.5)  # design: two cord holes at the top
CORD_R = R_OUT + 1.5  # design: 3 mm holes, just outside the round wall
WIRE_Z = 8.4          # design: battery wire leaves at the top, between the cord holes

# ---------- one piece: battery behind the board, no neck piece ----------
CELL = (32.0, 29.0, 5.0)  # design: largest cell between the three screws
CELL_Y = 2.6          # design
CELL_SWELL = 0.5      # design: free space above the cell
CELL_Z = HEADER_TOP + 0.2
BACK_ONE = CELL_Z + CELL[2] + CELL_SWELL + FACE

# ---------- neck piece ----------
BAT = (52.0, 34.5, 6.3)  # assumed, measure: 603450 cell, largest of three published sizes. SETS THE SIZE
BAT_TAIL = 2.0        # assumed, measure: protection circuit and wire bend at one end
BAT_SWELL = 0.7       # design: free space above the cell, it must never be squeezed
FLOOR = 1.2           # design: soft floor under the battery
NAPE_R = 100.0        # assumed, measure: curve of the back of the neck
B_A = BAT[0] / 2 + BAT_TAIL / 2 + 3.3   # design: half length without the loops
B_B = BAT[1] / 2 + 3.15                 # design: half height
B_CORNER, B_EDGE = 5.0, 3.6   # design: rounding, as large as the corners of the battery allow
B_TOP = FLOOR + BAT[2] + BAT_SWELL + FACE
B_SPLIT = 2.4         # design: height of the seam above the skin

# ---------- ear holder ----------
BONE = (14.0, 21.5, 7.9)  # published for Adafruit 1674; yours is assumed, measure. SETS THE SIZE
MIC = (10.0, 3.0)     # assumed, measure: contact microphone, diameter and thickness
EAR_T = FACE + BONE[2] - 0.4   # design: the transducer stands 0.4 mm proud and touches the skin first
HOOK_R = 12.5         # assumed, measure: curve over the top of the ear


# ================= shapes =================
hyp = np.hypot
def cut(a, *bs):
    for b in bs: a = np.maximum(a, -b)
    return a
def both(*ds):
    a = ds[0]
    for b in ds[1:]: a = np.maximum(a, b)
    return a
def join(*ds):
    a = ds[0]
    for b in ds[1:]: a = np.minimum(a, b)
    return a
def melt(a, b, k):                       # union with a soft fillet of about k
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.minimum(a, b) - h * h * k / 4
def round_both(a, b, r):                 # intersection with a round edge of radius r
    a, b = a + r, b + r
    return hyp(np.maximum(a, 0), np.maximum(b, 0)) + np.minimum(np.maximum(a, b), 0) - r
def between(v, lo, hi): return np.maximum(lo - v, v - hi)
def rect(x, y, hx, hy, r=0.0):           # rounded rectangle, half sizes
    a, b = np.abs(x) - hx + r, np.abs(y) - hy + r
    return hyp(np.maximum(a, 0), np.maximum(b, 0)) + np.minimum(np.maximum(a, b), 0) - r
def block(x, y, z, hx, hy, z0, z1, r=0.0): return both(rect(x, y, hx, hy, r), between(z, z0, z1))
def polygon(u, v, pts):                  # convex, corners in order, inside on the left; exact distance
    side = near = None
    for (a, b), (c, e) in zip(pts, pts[1:] + pts[:1]):
        dx, dy = c - a, e - b
        n = dx * dx + dy * dy
        t = np.clip(((u - a) * dx + (v - b) * dy) / n, 0, 1)
        dist = hyp(u - a - t * dx, v - b - t * dy)
        plane = ((u - a) * dy - (v - b) * dx) / n ** .5
        near = dist if near is None else np.minimum(near, dist)
        side = plane if side is None else np.maximum(side, plane)
    return np.where(side > 0, near, -near)
def turned(x, y, deg):                   # outwards along this angle, and across it
    c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg))
    return x * c + y * s, y * c - x * s


# ================= pendant =================
def soft_back(r, z, back=BACK_Z):        # flat back with a soft edge
    e, slope = 2.6, 2.2
    R, B, s = R_OUT - e, back - e, slope - e * (2 - 2 ** .5)
    return polygon(r, z, [(-99, -99), (R, -99), (R, B - s), (R - s, B), (-99, B)]) - e

def pebble(x, y, z, back=BACK_Z):        # outside of the closed pendant
    r, e = hyp(x, y), 1.0
    front = polygon(r, z, [(-99, RIM_Z + e), (R_OUT - e, RIM_Z + e), (R_OUT - e, 99), (-99, 99)]) - e
    return np.maximum(front, soft_back(r, z, back))

def room(x, y, z, back=BACK_Z):          # free space inside
    r = hyp(x, y)
    return np.maximum(r - (GLASS_R + GAP), soft_back(r, z, back) + FACE)

def usb_hole(x, y, z): return both(rect(y, z - USB_Z, USB_PLUG[0] / 2, USB_PLUG[1] / 2, 3.0), 20 - x)

def pendant_shell(x, y, z):
    r = hyp(x, y)
    d = pebble(x, y, z)
    crest = round_both(hyp(x, y - 13.6) - 17.0, between(z, 5.0, SPLIT_Z), 1.4)   # low crest for the cord, behind the round face
    d = np.maximum(melt(d, crest, 4.0), z - SPLIT_Z)
    ledge = both(23.4 - r, LEDGE_Z - z, (23.4 - r + z - (LEDGE_Z + 1.2)) / 2 ** .5)   # the glass lies on this
    ledge = cut(ledge, np.abs(x) - 6.0,                       # flat cables at top and bottom
                both(np.abs(y) - 5.2, -x))                    # USB-C port passes here
    d = cut(d, np.maximum(room(x, y, z), -ledge), usb_hole(x, y, z))
    for a in CORD_ANGLE:
        o, c = turned(x, y, a)
        d = cut(d, hyp(o - CORD_R, c) - 1.5)
    d = cut(d, both(hyp(x, z - WIRE_Z) - 1.3, 20 - y))
    for a in BTN_ANGLE:
        o, c = turned(x, y, a)
        d = cut(d, np.maximum(hyp(c, z - BTN_Z) - 2.0, -o))
    for a in MIC_ANGLE:
        for k in (-8, 0, 8):
            o, c = turned(x, y, a + k)
            d = cut(d, np.maximum(hyp(c, z - 8.8) - 0.8, -o))
    return d

def lid(x, y, z, back):                  # what both lids share
    r, top = hyp(x, y), back - FACE
    d = cut(np.maximum(pebble(x, y, z, back), SPLIT_Z - z), room(x, y, z, back))
    if back > BACK_Z:                    # the high lid starts as narrow as the shell ends
        d = np.maximum(d, (r - (R_OUT - 0.35) - (z - SPLIT_Z)) / 2 ** .5)
    ring = both(23.2 - r, r - np.where(z > SPLIT_Z, 25.2, 24.45), between(z, SPLIT_Z - 0.9, SPLIT_Z + 1.2))
    for a in BTN_ANGLE:
        o, c = turned(x, y, a)
        ring = cut(ring, both(np.abs(c) - 3.1, -o))
    ring = cut(ring, both(np.abs(y) - USB_PLUG[0] / 2 - .5, -x))
    d = join(d, both(ring, pebble(x, y, z, back) + 0.3))
    for px, py in POSTS:                 # three posts, screws go into the brass posts of the board
        d = join(d, both(hyp(x - px, y - py) - 2.1, between(z, POST_END, top + .5)))
    for px, py in POSTS:
        q = hyp(x - px, y - py)
        d = cut(d, q - 1.15, (q - (2.05 - (back - z))) / 2 ** .5)        # countersunk M2
    return cut(d, usb_hole(x, y, z))

def pendant_lid(x, y, z):
    d = lid(x, y, z, BACK_Z)
    m = rect(x - MOTOR_AT[0], y - MOTOR_AT[1], MOTOR[0] / 2 + .15, MOTOR[1] / 2 + .15, MOTOR_CORNER + .15)
    wall = both(between(m, 0, SIDE), between(z, max(LID_IN - MOTOR[2] * .8, CHIPS + .5), LID_IN + .5))
    d = join(d, cut(wall, both(np.abs(y - MOTOR_AT[1]) - 1.5, MOTOR_AT[0] - x)))      # gap for its wires
    return cut(d, block(x + 0.2, y + 18.75, z, 10.75, 1.7, 0, HEADER_TOP + 0.2, .5))  # shallow bay for the 8-pin socket

def pendant_lid_one_piece(x, y, z): return lid(x, y, z, BACK_ONE)

def button_caps(x, y, z):                # two loose caps, standing on their flange
    d = None
    for cx in (-4, 4):
        q = hyp(x - cx, y)
        one = np.minimum(round_both(q - 2.5, between(z, 0, 1.5), 0.3), round_both(q - 1.7, between(z, 0, 3.4), 0.6))
        d = one if d is None else np.minimum(d, one)
    return d


# ================= neck piece =================
# x along the neck, y up, z away from the skin. The skin side is a cylinder of radius NAPE_R.
# Soft base (TPU, touches the skin) snaps into a hard cover (PETG, holds the cord). No screws.
def w_(x, z): return hyp(x, z + NAPE_R) - NAPE_R      # height above the skin

def back_body(x, y, z):
    return round_both(round_both(rect(x, y, B_A, B_B, B_CORNER), z - B_TOP, B_EDGE), -w_(x, z), 1.2)

def back_room(x, y, z, gap=0.0):         # inside of the cover
    return round_both(rect(x, y, B_A - SIDE, B_B - SIDE, B_CORNER - SIDE), z - (B_TOP - FACE), B_EDGE - FACE) + gap

def back_holes(x, y, z):                 # wires leave at the upper corners, air at the lower ones
    w = w_(x, z) - 3.5
    return both(join(hyp(y - 12, w) - 1.2, hyp(y + 9, w + .5) - 0.8, hyp(y + 12.5, w + .5) - 0.8), 24 - np.abs(x))

def snap(x, y, z, r):                    # bead on the base, groove in the cover
    return both(hyp(np.abs(y) - (B_B - SIDE - 0.25), w_(x, z) - 4.0) - r, np.abs(x) - 15 - r)

def back_base(x, y, z):
    w, body = w_(x, z), back_body(x, y, z)
    inside = back_room(x, y, z, 0.15)
    d = both(body, w - B_SPLIT)
    d = join(d, both(inside, z - FLOOR, 1.0 - w))                                # flat bed for the battery
    lip = both(inside, B_B - SIDE - 1.2 - np.abs(y), np.abs(x) - 20, between(w, 1.0, 5.4))
    d = join(d, lip, both(snap(x, y, z, 0.5), 1.0 - w))
    d = cut(d, both(rect(x, y, BAT[0] / 2 + BAT_TAIL / 2 + .3, BAT[1] / 2 + .3, 1.0), FLOOR - z))
    bay = both(17 - np.abs(x), between(np.abs(y), 6, 15.5), FLOOR - w, back_room(x, y, z))     # wires, below the cell
    return cut(d, bay, back_holes(x, y, z))

def back_cover(x, y, z):
    w = w_(x, z)
    d = back_body(x, y, z)
    t = np.arcsin((B_A + 0.3) / (NAPE_R + 4.0))                                   # cord loop at each end
    u = np.abs(x) * np.cos(t) - (z + NAPE_R) * np.sin(t)
    v = np.abs(x) * np.sin(t) + (z + NAPE_R) * np.cos(t) - NAPE_R - 4.1
    q = hyp(u - 1.9, y)
    d = melt(d, round_both(q - 3.1, np.abs(v) - 1.5, 1.0), 2.0)
    return cut(both(d, B_SPLIT - w), back_room(x, y, z), q - 1.6, back_holes(x, y, z), snap(x, y, z, 0.6))


# ================= ear holder =================
# x forward, y up, z from the outer face (0) to the skin (EAR_T)
MIC_Y = -BONE[1] / 2 - SIDE - MIC[0] / 2 - 0.2
def ear_holder(x, y, z):
    fit = 0.1                                                      # TPU grips, so little clearance
    pod = melt(rect(x, y, BONE[0] / 2 + fit + SIDE, BONE[1] / 2 + fit + SIDE, 3.4),
               hyp(x, y - MIC_Y) - (MIC[0] / 2 + fit + SIDE), 7.0)
    d = round_both(round_both(pod, -z, 1.5), z - EAR_T, 0.6)
    cx, cy = HOOK_R - 3.0, BONE[1] / 2 - 2.0                        # hook over the ear
    a = np.arctan2(y - cy, x - cx)
    a = np.where(a < -2.2, a + 2 * np.pi, a)
    a = np.clip(a, 0.15, np.pi)
    thick = 1.6 + 0.4 * np.clip((a - 2.2) / 0.94, 0, 1)
    tube = np.sqrt((x - cx - HOOK_R * np.cos(a)) ** 2 + (y - cy - HOOK_R * np.sin(a)) ** 2 + (z - 1.4) ** 2) - thick
    d = np.maximum(melt(d, tube, 3.0), -z)
    seat = EAR_T - 0.2 - MIC[1]
    mic = hyp(x, y - MIC_Y)
    d = cut(d, both(rect(x, y, BONE[0] / 2 + fit, BONE[1] / 2 + fit, 2.0), FACE - z), both(mic - (MIC[0] / 2 + fit), seat - z))
    wire = both(hyp(x, z - 2.1) - 1.1, y + 5, -40 - y)              # one wire channel, out at the lower tip
    return cut(d, wire, both(np.abs(x) - 1.1, mic - MIC[0] / 2, between(z, 2.1, seat + 1)))


# ================= mesh =================
def mesh(f, lo, hi, h):
    """Surface nets: one point in each cell the surface crosses, one quad for each crossed edge."""
    ax = [np.arange(a - 2 * h + 0.0137, b + 2.5 * h, h) for a, b in zip(lo, hi)]
    n = [len(a) for a in ax]
    v = np.broadcast_to(f(ax[0][:, None, None], ax[1][None, :, None], ax[2][None, None, :]), n).astype(np.float64)
    v = np.where(np.abs(v) < 1e-7, 1e-7, v)
    v = untangle(v)
    s = v < 0
    corner = lambda a, i, j, k: a[i:n[0] - 1 + i, j:n[1] - 1 + j, k:n[2] - 1 + k]
    count = sum(corner(s, i, j, k).astype(np.int8) for i in (0, 1) for j in (0, 1) for k in (0, 1))
    c = np.argwhere((count > 0) & (count < 8))
    pos, hits = np.zeros((len(c), 3)), np.zeros(len(c))
    for axis in range(3):
        for i in (0, 1):
            for j in (0, 1):
                p = np.insert(np.array([i, j]), axis, 0); q = p.copy(); q[axis] = 1
                a, b = v[tuple((c + p).T)], v[tuple((c + q).T)]
                m = (a < 0) != (b < 0)
                pt = np.tile(p.astype(float), (len(c), 1))
                pt[m, axis] = a[m] / (a[m] - b[m])
                pos[m] += pt[m]; hits += m
    pts = (c + pos / hits[:, None]) * h + np.array([a[0] for a in ax])
    for _ in range(2):                   # pull each point onto the true surface
        F = lambda q: f(q[:, 0], q[:, 1], q[:, 2])
        g = np.stack([F(pts + o) - F(pts - o) for o in np.eye(3) * h / 10], 1) / (h / 5)
        g2 = (g * g).sum(1)
        pts -= g * np.where(g2 > .5, np.clip(F(pts), -h / 4, h / 4) / np.maximum(g2, .5), 0)[:, None]
    index = np.full([k - 1 for k in n], -1, np.int32)
    index[tuple(c.T)] = np.arange(len(c))
    tris = []
    for axis in range(3):
        u, w = (axis + 1) % 3, (axis + 2) % 3
        t = np.moveaxis(s, axis, 0)
        e = np.argwhere(np.moveaxis(t[:-1] != t[1:], 0, axis))
        inside_first = s[tuple(e.T)]
        def cell(du, dw):
            g = e.copy(); g[:, u] -= du; g[:, w] -= dw
            return index[tuple(g.T)]
        quad = np.stack([cell(1, 1), cell(0, 1), cell(0, 0), cell(1, 0)], 1)
        quad[~inside_first] = quad[~inside_first][:, ::-1]
        P = pts[quad]
        short = ((P[:, 0] - P[:, 2]) ** 2).sum(1) <= ((P[:, 1] - P[:, 3]) ** 2).sum(1)
        tris += [quad[short][:, [0, 1, 2]], quad[short][:, [0, 2, 3]], quad[~short][:, [0, 1, 3]], quad[~short][:, [1, 2, 3]]]
    return pts, np.concatenate(tris)

def untangle(v):
    """Where two edges of the material would touch in a single line, fill or open one grid point."""
    for turn in range(40):
        s, todo = v < 0, []
        for a, b in ((0, 1), (0, 2), (1, 2)):
            def at(i, j):
                k = [slice(None)] * 3
                k[a], k[b] = slice(i, v.shape[a] - 1 + i), slice(j, v.shape[b] - 1 + j)
                return tuple(k)
            crossed = (s[at(0, 0)] == s[at(1, 1)]) & (s[at(0, 1)] == s[at(1, 0)]) & (s[at(0, 0)] != s[at(0, 1)])
            for f in np.argwhere(crossed):
                corners = [tuple(f + i * np.eye(3, dtype=int)[a] + j * np.eye(3, dtype=int)[b]) for i in (0, 1) for j in (0, 1)]
                todo.append(min(corners, key=lambda c: abs(v[c]) if turn < 5 or v[c] > 0 else 99))
        if not todo: break
        for c in set(todo): v[c] = -1e-3 if turn > 4 else -np.sign(v[c]) * 1e-3
    return v

def bodies(tris, n):                     # number of separate surfaces
    lab = np.arange(n)
    while True:
        m = lab[tris].min(1); new = lab.copy()
        for k in range(3): np.minimum.at(new, tris[:, k], m)
        new = new[new]
        if (new == lab).all(): return len(np.unique(lab[tris[:, 0]]))
        lab = new

def slim(pts, tris, tol):
    """Join neighbouring points while the surface moves less than tol (quadric error, as in Garland and Heckbert)."""
    A, B, C = (pts[tris[:, k]] for k in range(3))
    n = np.cross(B - A, C - A); n /= np.linalg.norm(n, axis=1)[:, None] + 1e-15
    e = np.c_[n, -(n * A).sum(1)]
    q = np.stack([e[:, i] * e[:, j] for i in range(4) for j in range(i, 4)], 1)      # aa ab ac ad bb bc bd cc cd dd
    Q = np.zeros((len(pts), 10))
    for k in range(3): np.add.at(Q, tris[:, k], q)
    Q, P, F = Q.tolist(), pts.tolist(), tris.tolist()
    around = [set() for _ in P]
    for i, f in enumerate(F):
        for a in f: around[a].add(i)
    age, heap, limit = [0] * len(P), [], tol * tol
    def error(q, x, y, z):
        return (q[0]*x*x + 2*q[1]*x*y + 2*q[2]*x*z + 2*q[3]*x + q[4]*y*y + 2*q[5]*y*z + 2*q[6]*y + q[7]*z*z + 2*q[8]*z + q[9])
    def offer(a, b):
        q = [s + t for s, t in zip(Q[a], Q[b])]
        p, r = P[a], P[b]
        size = (p[0] - r[0]) ** 2 + (p[1] - r[1]) ** 2 + (p[2] - r[2]) ** 2
        if size > 100: return
        mid = [(s + t) / 2 for s, t in zip(p, r)]
        spots = [p, r, mid]
        xx, xy, xz, xd, yy, yz, yd, zz, zd, _ = q
        c0, c1, c2 = yy * zz - yz * yz, xz * yz - xy * zz, xy * yz - xz * yy
        det = xx * c0 + xy * c1 + xz * c2
        if det > 1e-2:
            s = [-(xd * c0 + yd * c1 + zd * c2) / det,
                 -(xd * c1 + yd * (xx * zz - xz * xz) + zd * (xy * xz - xx * yz)) / det,
                 -(xd * c2 + yd * (xy * xz - xx * yz) + zd * (xx * yy - xy * xy)) / det]
            if sum((u - v) ** 2 for u, v in zip(s, mid)) < size: spots.append(s)
        cost, spot = min((max(error(q, *s), 0), s) for s in spots)
        if cost <= limit: heapq.heappush(heap, (cost + 1e-6 * size, a, b, age[a], age[b], spot))
    def normal(p, r, s):
        a, b, c, d, e, f = r[0]-p[0], r[1]-p[1], r[2]-p[2], s[0]-p[0], s[1]-p[1], s[2]-p[2]
        return b * f - c * e, c * d - a * f, a * e - b * d
    for a, b in {(min(f[i], f[i - 1]), max(f[i], f[i - 1])) for f in F for i in range(3)}: offer(a, b)
    while heap:
        _, a, b, ta, tb, spot = heapq.heappop(heap)
        if age[a] != ta or age[b] != tb: continue
        near = lambda v: {u for i in around[v] for u in F[i]} - {v}
        if len(near(a) & near(b)) != 2: continue                    # would pinch the surface
        both_, ok = around[a] & around[b], True
        for v in (a, b):
            for i in around[v] - both_:
                old = [P[u] for u in F[i]]
                m, k = normal(*old), normal(*[spot if u == v else P[u] for u in F[i]])
                lm, lk = sum(t * t for t in m) ** .5, sum(t * t for t in k) ** .5
                if lk < 1e-5 or sum(s * t for s, t in zip(m, k)) < 0.8 * lm * lk: ok = False; break
            if not ok: break
        if not ok: continue
        for i in both_:
            for u in F[i]: around[u].discard(i)
            F[i] = None
        for i in around[b]: F[i] = [a if u == b else u for u in F[i]]
        around[a] |= around[b]; around[b] = set(); P[a] = spot
        Q[a] = [s + t for s, t in zip(Q[a], Q[b])]
        age[a] += 1; age[b] = -1
        for u in near(a): offer(min(a, u), max(a, u))
    F = np.array([f for f in F if f])
    used, F = np.unique(F, return_inverse=True)
    return np.array(P)[used], F.reshape(-1, 3)

def walls(f, pts, tris):
    n = len(pts)
    A, B, C = (pts[tris[:, k]] for k in range(3))
    cross = np.cross(B - A, C - A)
    # wall: from surface points straight through the material to the other side
    vn = np.zeros_like(pts)
    for k in range(3): np.add.at(vn, tris[:, k], cross)
    vn /= np.linalg.norm(vn, axis=1)[:, None] + 1e-12
    pick = np.random.default_rng(1).choice(n, min(n, 12000), replace=False)
    p, d = pts[pick], -vn[pick]
    F = lambda q: f(q[:, 0], q[:, 1], q[:, 2])
    wall = np.full(len(p), np.nan)
    for t in np.arange(0.3, 4.0, 0.1):
        out = np.isnan(wall) & (F(p + d * t) > 0)
        wall[out] = t
    q = p + d * np.nan_to_num(wall, nan=9.)[:, None]
    g = np.stack([F(q + o) - F(q - o) for o in np.eye(3) * 0.05], 1)
    g /= np.linalg.norm(g, axis=1)[:, None] + 1e-12
    real = ~np.isnan(wall) & ((g * d).sum(1) > 0.9)                 # two faces that look away from each other
    thin = np.sort(wall[real])
    where = p[real][np.argmin(wall[real])].round(1).tolist()
    return (f'wall: thinnest {thin[0]:.1f} at {where}, 2 % below {np.quantile(thin, .02):.1f}, middle {np.median(thin):.1f}')

def write_stl(path, pts, tris):
    P = pts[tris].astype('<f4')
    nrm = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    nrm /= np.linalg.norm(nrm, axis=1)[:, None] + 1e-12
    rec = np.zeros(len(tris), dtype=[('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')])
    rec['n'], rec['v'] = nrm, P
    path.write_bytes(b'Cauta necklace, millimetres'.ljust(80) + np.uint32(len(tris)).tobytes() + rec.tobytes())

def read_back(path):
    """Checks the file itself: every edge has two triangles that run in opposite directions."""
    raw = path.read_bytes()
    P = np.frombuffer(raw, dtype=[('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')], offset=84)['v'].reshape(-1, 3)
    pts, tris = np.unique(P, axis=0, return_inverse=True)
    tris = tris.reshape(-1, 3).astype(np.int64); n = len(pts)
    e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    fwd, back = np.sort(e[:, 0] * n + e[:, 1]), np.sort(e[:, 1] * n + e[:, 0])
    tight = np.array_equal(fwd, back) and len(np.unique(fwd)) == len(fwd)
    A, B, C = (pts[tris[:, k]].astype(float) for k in range(3))
    size = np.ptp(pts, axis=0)
    return (f'{len(raw) / 1e6:.2f} MB  {len(tris):6d} triangles  watertight={tight}  bodies={bodies(tris, n)}  '
            f'{(A * np.cross(B, C)).sum() / 6000:.2f} cm3  {size[0]:.1f} x {size[1]:.1f} x {size[2]:.1f} mm')

# name: function, box, grid, how to turn it for the printer (rows of a rotation)
FLIP, KEEP, EDGE = [[1, 0, 0], [0, -1, 0], [0, 0, -1]], np.eye(3).tolist(), [[1, 0, 0], [0, 0, 1], [0, -1, 0]]
PARTS = {
    'pendant_shell': (pendant_shell, (-27, -27, 0), (27, 32, 11), 0.285, FLIP),
    'pendant_lid': (pendant_lid, (-27, -27, 9), (27, 27, BACK_Z), 0.27, FLIP),
    'pendant_lid_one_piece': (pendant_lid_one_piece, (-27, -27, 9), (27, 27, BACK_ONE), 0.3, FLIP),
    'button_caps': (button_caps, (-7, -3, 0), (7, 3, 3.5), 0.16, KEEP),
    'back_base': (back_base, (-B_A, -B_B, -6), (B_A, B_B, 5), 0.27, EDGE),
    'back_cover': (back_cover, (-B_A - 6, -B_B, -6), (B_A + 6, B_B, B_TOP), 0.3, EDGE),
    'ear_holder': (ear_holder, (-9, -25, 0), (26, 26, EAR_T), 0.25, KEEP),
}


# ================= does everything fit? =================
def points(x0, x1, y0, y1, z0, z1, h=0.4):
    g = [np.linspace(a, b, max(2, int((b - a) / h) + 1)) for a, b in ((x0, x1), (y0, y1), (z0, z1))]
    return [a.ravel() for a in np.meshgrid(*g, indexing='ij')]

def disc(cx, cy, r, z0, z1):
    x, y, z = points(-r, r, -r, r, z0, z1)
    k = hyp(x, y) <= r
    return x[k] + cx, y[k] + cy, z[k]

def fits():
    """Smallest distance from a bought part to the print. Negative means that they collide.
    Parts that rest on a face (motor, batteries): the first 0.5 mm above it is left out."""
    case = lambda x, y, z: join(pendant_shell(x, y, z), pendant_lid(x, y, z))
    one = lambda x, y, z: join(pendant_shell(x, y, z), pendant_lid_one_piece(x, y, z))
    back = lambda x, y, z: join(back_base(x, y, z), back_cover(x, y, z))
    flat = lambda *f: lambda *p: both(*(g(*p) for g in f))
    L, c = BAT[0] / 2 + BAT_TAIL / 2, CELL
    mx, my = MOTOR_AT
    tests = {
        'glass': (case, disc(0, 0, GLASS_R, 0.5, GLASS_BACK)),
        'circuit board': (case, disc(0, 0, PCB_R, 5.3, PCB_BACK)),
        'flat chips': (case, disc(0, 0, 20, PCB_BACK, CHIPS)),
        'USB-C port': (case, points(15.4, USB_X, -4.5, 4.5, PCB_BACK, 9.9)),
        'SPK and BAT sockets': (case, np.concatenate([points(-11, -2.4, 15.6, 19.6, PCB_BACK, CONN_TOP), points(2.8, 11, 15.6, 19.6, PCB_BACK, CONN_TOP)], 1)),
        '8-pin socket': (case, points(-10.6, 10.2, -20.1, -17.4, PCB_BACK, HEADER_TOP)),
        'motor': (case, disc(mx, my, MOTOR[0] / 2, LID_IN - MOTOR[2], LID_IN - .5)),
        'motor above the chips': (lambda x, y, z: z - CHIPS, disc(mx, my, 1, LID_IN - MOTOR[2], LID_IN)),
        'one piece: cell': (one, points(-c[0] / 2, c[0] / 2, CELL_Y - c[1] / 2, CELL_Y + c[1] / 2, CELL_Z, CELL_Z + c[2])),
        'one piece: 8-pin socket': (one, points(-10.6, 10.2, -20.1, -17.4, PCB_BACK, HEADER_TOP)),
        'neck battery': (back, points(-L, L, -BAT[1] / 2, BAT[1] / 2, FLOOR + .5, FLOOR + BAT[2])),
        'neck battery, swollen': (back, points(2 - L, L - 2, 2 - BAT[1] / 2, BAT[1] / 2 - 2, FLOOR + .5, FLOOR + BAT[2] + BAT_SWELL - .02)),
        'shell against lid': (flat(pendant_shell, pendant_lid), points(-27, 27, -27, 27, 9.8, SPLIT_Z - .01, .25)),
        'shell against high lid': (flat(pendant_shell, pendant_lid_one_piece), points(-27, 27, -27, 27, 9.8, SPLIT_Z - .01, .25)),
        'base against cover': (flat(back_base, back_cover), points(-B_A, B_A, -B_B, B_B, -5, 6, .25)),
    }
    print('Smallest distance to the print in mm (below 0 = collision):')
    for k, (f, p) in tests.items(): print(f'  {k:24s} {f(*p).min():6.2f}')


def build(name):
    f, lo, hi, h, turn = PARTS[name]
    pts, tris = mesh(f, lo, hi, h)
    wall = walls(f, pts, tris)
    pts, tris = slim(pts, tris, DETAIL)
    mid = pts[tris].mean(1)
    off = np.quantile(np.abs(f(mid[:, 0], mid[:, 1], mid[:, 2])), .99)
    out = pts @ np.array(turn, float).T
    path = HERE / f'{name}.stl'
    write_stl(path, out - [0, 0, out[:, 2].min()], tris)
    return f'{name:22s} {read_back(path)}\n{"":22s} {wall}; 99 % of the surface within {off:.3f} mm'

if __name__ == '__main__':
    t0 = time.time()
    names = [n for n in PARTS if len(sys.argv) < 2 or any(a in n for a in sys.argv[1:])]
    with Pool() as pool:
        for line in pool.imap(build, names): print(line, flush=True)
    fits()
    print(f'{time.time() - t0:.0f} s')
