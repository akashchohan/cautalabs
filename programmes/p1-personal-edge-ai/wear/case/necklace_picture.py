#!/usr/bin/env python3
"""Draws necklace.png from the same shapes as necklace.py. Needs macOS for the text, see draw.py."""
import sys
sys.dont_write_bytecode = True
import numpy as np
import make as m
import neckband as n
import necklace as k
from draw import BOARD, BRASS, DARK, GREY, MINT, WHITE, canvas, caption, draw, note, part, save, svg, text, turn

SKIN, SILVER, WIRE = (.27, .37, .33), (.86, .88, .90), (.10, .16, .14)
O, M = (0, 0, 0), np.array

def body(x, y, z):                       # plain head, ears, neck, shoulders and chest
    x, y, z = np.broadcast_arrays(x, y, z)
    a = np.abs(x)
    d = n.head(x, y, z)
    d = m.melt(d, n.egg(x, y, z, (0, 93, -16), (9, 14, 19)), 18)
    ear = n.egg((a - 80) * .87 + (y + 8) * .5, (y + 8) * .87 - (a - 80) * .5, z + 3 + .12 * y, (0, 0, 0), (4.2, 17, 30))
    d = m.melt(d, ear, 9)
    d = m.melt(d, n.neck(np.stack([x.ravel(), y.ravel(), z.ravel()], 1)).reshape(x.shape), 14)
    d = m.melt(d, n.egg(x, y, z, (0, -42, -242), (205, 78, 104)), 34)
    d = m.melt(d, n.egg(x, y, z, (0, -34, -330), (165, 104, 190)), 40)
    return m.round_both(d, m.rect(x, z + 60, 150, 275, 40), 12)

at = lambda f, p: f(p[:, 0], p[:, 1], p[:, 2])
def on_skin(p, high):                    # move points out to "high" above the skin
    p = p.copy()
    for _ in range(25):
        g = np.stack([at(body, p + o) - at(body, p - o) for o in np.eye(3) * .5], 1)
        g /= np.linalg.norm(g, axis=1)[:, None] + 1e-9
        p -= g * np.clip(at(body, p) - high, -6, 6)[:, None] * .7
    return p
def curve(pts, step):                    # even steps along a soft line through points
    L = np.concatenate([n.smooth([p[:2] for p in pts], 14), n.smooth([(p[2], 0) for p in pts], 14)[:, :1]], 1)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(L, axis=0), axis=1))]
    t = np.arange(0, s[-1], step)
    return np.stack([np.interp(t, s, L[:, i]) for i in range(3)], 1)
def frames(L):
    t = np.gradient(L, axis=0); t /= np.linalg.norm(t, axis=1)[:, None]
    a = np.zeros_like(L); v = np.cross(t[0], [.3, .5, .8])
    for i in range(len(L)):
        v = v - (v @ t[i]) * t[i]; v /= np.linalg.norm(v); a[i] = v
    return a, np.cross(t, a)
def wound(L, r, pitch):                  # a line that turns around another line
    a, b = frames(L)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(L, axis=0), axis=1))] * 2 * np.pi / pitch
    ends = np.clip(np.minimum(np.arange(len(L)), np.arange(len(L))[::-1]) / 12, 0, 1)
    return L + ((a * np.cos(s)[:, None] + b * np.sin(s)[:, None]) * (r * ends)[:, None])
def rope(L, r, sides=8):                 # round wire along a line
    a, b = frames(L); u = np.arange(sides) * 2 * np.pi / sides
    pts = (L[:, None] + r * (a[:, None] * np.cos(u)[None, :, None] + b[:, None] * np.sin(u)[None, :, None])).reshape(-1, 3)
    i = np.arange(len(L) - 1)[:, None] * sides; j = np.arange(sides); q = (j + 1) % sides
    A, B, C, D = i + j, i + q, i + sides + q, i + sides + j
    return pts, np.concatenate([np.stack([A, B, C], -1).reshape(-1, 3), np.stack([A, C, D], -1).reshape(-1, 3)])

# ---------- the chain, 500 mm long, lying on the body ----------
def half_chain(side, low):
    rough = M([[0, -118, -128], [40, -95, -122], [66, -45, -124], [60, 10, -150], [34, 45, low + 48], [11, 58, low + 6]]) * [side, 1, 1]
    return on_skin(curve(rough, 3.0), 1.4)
length = lambda L: np.linalg.norm(np.diff(L, axis=0), axis=1).sum()
low = min(range(-290, -190, 5), key=lambda z: abs(2 * length(half_chain(1, z)) + 25 - 500))
right, left = half_chain(1, low), half_chain(-1, low)
print(f'chain drawn: {length(right) + length(left) + 25:.0f} mm')
face = on_skin(M([[0., 90, low - 24]]), 1.0)[0]
a_, b_ = on_skin(M([[0., 90, low - 4], [0., 90, low - 46]]), 1.0)
up = (a_ - b_) / np.linalg.norm(a_ - b_); out = M([0, up[2], -up[1]])                         # the pendant lies flat on the chest
def hang(p): return face + p[:, :1] * [1, 0, 0] + p[:, 1:2] * up + (k.DEEP - p[:, 2:3]) * out
hole = hang(M([[12.5, k.POGO_Y, k.TUNNEL_Z], [-12.5, k.POGO_Y, k.TUNNEL_Z]]))
chains = []
for L, h, s in ((right, hole[0], 1), (left, hole[1], -1)):
    keep = L[:-8]; chains.append(np.concatenate([keep, curve([keep[-1], (keep[-1] * .5 + h * .5) + out * 2, h, h - [s * 12.5, 0, 0]], 2.0)[1:]]))

def placed(mesh, to):
    pts, tris = mesh; q = to(pts)
    A, B, C = (q[tris[:, i]] for i in range(3))
    return q, tris if (A * np.cross(B, C)).sum() > 0 else tris[:, ::-1]

# ---------- the wire: around the chain to the back, then a soft spiral up to the ear ----------
SIDE = 1
fine = lambda L: curve(L[::4], .8)
up_chain = wound(fine(chains[0]), 1.7, 20)
tip = k.ear_to_head(M([[-4.5, k.MIC_AT[1] - 6, 3.4]]), SIDE)[0]
start = right[0]
way = on_skin(curve([start, start + [6, 6, 22], [34, -70, -78], [58, -38, -56], tip + [-3, -4, -8], tip], 1.0), 3.6)
way[-10:] = np.linspace(way[-10], tip, 10)
spiral = wound(curve(way[::6], .35), 2.4, 4.2)
clip = on_skin(M([[0., -120, -128]]), .4)[0]

glass = (lambda x, y, z: m.round_both(m.hyp(x, y) - m.GLASS_R, m.between(z, 0, 1.1), .5), (-25, -25, 0), (25, 25, 1.2), .3)
def board(x, y, z):
    d = m.both(m.hyp(x, y) - m.PCB_R, m.between(z, 5.3, m.PCB_BACK))
    d = m.join(d, m.both(m.hyp(x, y) - 21.5, m.between(z, 1, 5.4)), m.block(x - 19.6, y, z, 4.2, 4.5, 6.8, 9.9, .6), m.block(x + .2, y + 18.7, z, 10.4, 1.3, 6.8, m.HEADER_TOP, .2))
    return m.join(d, *(m.block(x - a, y - 17.6, z, 4.2, 2, 6.8, m.CONN_TOP, .4) for a in (-6.7, 6.8)),
                  *(m.both(m.hyp(x - a, y - b) - m.POST_R, m.between(z, 6.8, m.POST_END)) for a, b in m.POSTS))
battery = (lambda x, y, z: m.round_both(m.rect(x, y, k.BAT[0] / 2, k.BAT[1] / 2, 1.5), m.between(z, 0, k.BAT[2]), 1.4), (-16, -23, 0), (16, 23, 9.6), .35)
motor = (lambda x, y, z: m.round_both(m.hyp(y, z - 5) - 5, np.abs(x) - 1.5, .3), (-2, -6, -1), (2, 6, 11), .25)
GLASS, PCB = part(glass), part((board, (-24, -24, 1), (24, 24, 12.6), .3))
shell, plate, back, holder = (part('necklace_' + p) for p in ('shell', 'plate', 'back', 'holder'))
PINS = part((lambda x, y, z: m.join(m.both(m.rect(x, y, k.POGO[0] / 2, k.POGO[1] / 2, .3), m.between(z, 0, k.POGO[2])), *(m.both(m.hyp(x - a, y) - .8, m.between(z, -.9, 1)) for a in (-3.8, -1.27, 1.27, 3.8))), (-8, -3, -1.5), (8, 3, 5), .16))
PADS = part((lambda x, y, z: m.both(m.rect(x, y, k.POGO[0] / 2, k.POGO[1] / 2, .3), m.between(z, 0, k.POGO[2] + .02)), (-8, -3, -.5), (8, 3, 5), .2))
at_holder, at_ring = (0, k.POGO_Y, k.HOLDER_Z - .02), (0, k.POGO_Y, m.SPLIT_Z - k.POGO[2])
CAPS = part('button_caps')
whole = lambda last: [(shell, O, WHITE, .25), (GLASS, O, DARK, .55)] + [(p, O, MINT, .2) for p in last]

R0 = lambda mesh: placed(mesh, hang)
ear = placed(part('ear_pod'), k.ear_to_head)
hook = rope(k.ear_to_head(curve(M([[6.9, 6, 3.6], [7.2, 14, 3.8], [10, 20.5, 4.4], [15, 23, 5], [20.5, 21, 5.4], [23, 16, 5.6]]), .5)), .5)
bone = placed(part((lambda x, y, z: m.round_both(m.rect(x, y, m.BONE[0] / 2, m.BONE[1] / 2, 2), m.between(z, 1.05, m.EAR_T + .4), .5), (-8, -11, 1), (8, 11, 10), .3)), k.ear_to_head)
clipped = placed(part('nape_clip'), lambda p: clip + p * [1, 1, 1] @ M([[1, 0, 0], [0, .35, .94], [0, -.94, .35]]))
B = part((body, (-156, -145, -348), (156, 122, 136), 2.2))
scene = [(B, O, SKIN, .03), (rope(fine(chains[0]), .9), O, SILVER, .6), (rope(fine(chains[1]), .9), O, SILVER, .6), (rope(up_chain, .8), O, WIRE, .3), (rope(spiral, .75, 7), O, WIRE, .3),
         (R0(shell), O, WHITE, .25), (R0(GLASS), O, DARK, .05), (R0(plate), O, MINT, .2), (R0(back), O, MINT, .2), (R0(holder), O, MINT, .2), (hook, O, WHITE, .4), (clipped, O, MINT, .2), (ear, O, MINT, .2), (bone, O, GREY, .2)]

def view(yaw, pitch):                    # yaw 0 = from behind, 90 = from the right, 180 = from the front
    a, b = np.radians(yaw), np.radians(pitch)
    Y = M([[np.cos(a), np.sin(a), 0], [0, 0, 1], [np.sin(a), -np.cos(a), 0]])
    return M([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]]) @ Y

img = canvas(((300, 480, 430), (840, 480, 430), (1450, 330, 330), (1450, 830, 360)))
K = 1.6
front = draw(img, scene, view(180, 2), (270, 420), K)
rear = draw(img, scene, view(38, 6), (745, 420), K)
everything = whole((plate, back)) + [(PADS, at_ring, BRASS, .3)]
big = draw(img, everything + [(holder, O, MINT, .2)], turn(24, 12), (1195, 300), 4.4)
sidev = draw(img, everything + [(holder, O, WHITE, .2)], turn(-90, 0), (1405, 300), 4.4)
off = 17
apart = draw(img, everything + [(holder, (0, 0, off), WHITE, .2), (PINS, (0, k.POGO_Y, k.HOLDER_Z + off), BRASS, .3)], turn(-128, 16), (1610, 315), 3.7)
g = 34
ex = draw(img, [(shell, O, WHITE, .25), (GLASS, (0, 0, -.8 * g), DARK, .55), (PCB, (0, 0, .7 * g), BOARD, .2), (plate, (0, 0, 1.5 * g), MINT, .2), (part(battery), (0, 0, k.SEAT + 2.4 * g), BRASS, .2),
                (part(motor), (k.MOTOR_UP[0] - 4, k.MOTOR_UP[1] - 26, k.SEAT + 1.9 * g), GREY, .3), (back, (0, 0, 3.7 * g), MINT, .2), (PADS, at_ring, BRASS, .3)], turn(-52, 10), (1170, 850), 3.7)

text(60, 66, 'Cauta necklace', 34, '#eafff5', 'start', 500)
text(60, 98, 'The pendant clicks off a small holder on your own silver chain. A thin wire follows the chain to the back and goes up to one ear.', 19, '#8fb5a4', 'start')
for to, frame in ((front, hang), (big, lambda p: p)):       # something on the screen
    o, ex_, ey = (to(frame(M([p], float))[0]) for p in ([0, 0, 0], [-1, 0, 0], [0, -1, 0]))
    ex_, ey = ex_ - o, ey - o
    svg.append(f'<g transform="matrix({ex_[0]:.4f} {ex_[1]:.4f} {ey[0]:.4f} {ey[1]:.4f} {o[0]:.1f} {o[1]:.1f})" text-anchor="middle"><circle r="19.4" fill="none" stroke="#17392c" stroke-width=".7"/>'
               '<path d="M0 -19.4A19.4 19.4 0 0 1 18.45 6" fill="none" stroke="#7fe0b8" stroke-width=".7" stroke-linecap="round"/>'
               '<text y="1.5" font-size="11" font-weight="500" fill="#eafff5">10:24</text><text y="8" font-size="3.6" fill="#8fc7ae">Next: call at 11</text></g>')
caption(270, 1090, 'From the front', 'plain figure, not a real person')
caption(745, 1090, 'From behind', 'the spiral stretches when you turn your head')
note(front(hang(M([[-24.0, 0, 4]]))[0]), 410, 1000, 'pendant with the battery inside', 'middle', False)
note(rear(clip), 560, 740, 'soft clip on the chain', 'middle', False)
note(rear(way[len(way) // 2]), 900, 560, 'spiral wire', 'start')
note(rear(k.ear_to_head(M([[0., 0, 4]]))[0]), 850, 190, 'bone pad and skin microphone, behind one ear', 'middle')
caption(1195, 505, 'The pendant', f'{2 * m.R_OUT:.0f} mm wide')
caption(1400, 505, 'From the side', f'{k.DEEP:.1f} mm thick')
caption(1640, 505, 'Coming off', 'pegs carry it, magnets hold it')
note(apart(M([0, k.POGO_Y, k.HOLDER_Z + off])), 1640, 130, 'holder, stays on the chain')
caption(1450, 1090, 'What is inside', 'from the screen to the back')
note(ex(M([0, 24, -.8 * g])), 1105, 660, 'glass'); note(ex(M([0, 31, 7])), 1230, 625, 'ring')
note(ex(M([0, 22, .7 * g + 8])), 1330, 660, 'board'); note(ex(M([-14, 20, 1.5 * g + 12])), 1420, 625, 'plate')
note(ex(M([0, 22, k.SEAT + 2.4 * g + 5])), 1540, 660, 'your battery'); note(ex(M([0, 23, 3.7 * g + 18])), 1700, 650, 'back')
note(ex(M([k.MOTOR_UP[0] - 4, k.MOTOR_UP[1] - 31, k.SEAT + 1.9 * g + 5])), 1480, 1020, 'vibration motor', up=False)
save(img, 'necklace.png')
