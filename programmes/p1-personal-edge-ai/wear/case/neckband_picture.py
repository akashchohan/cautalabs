#!/usr/bin/env python3
"""Draws neckband.png from the same shapes as neckband.py. Needs macOS for the text, see draw.py."""
import sys
sys.dont_write_bytecode = True
import numpy as np
import make as m
import neckband as n
from draw import BRASS, BOARD, GREY, MINT, WHITE, canvas, caption, draw, note, part, save, svg, text

SKIN = (.27, .37, .33)
O = (0, 0, 0)

def body(x, y, z):                       # plain head, ears, neck and shoulders
    x, y, z = np.broadcast_arrays(x, y, z)
    a = np.abs(x)
    d = n.head(x, y, z)
    d = m.melt(d, n.egg(x, y, z, (0, 93, -16), (9, 14, 19)), 18)                        # nose
    ear = n.egg((a - 80) * .87 + (y + 8) * .5, (y + 8) * .87 - (a - 80) * .5, z + 3 + .12 * y, (0, 0, 0), (4.2, 17, 30))
    d = m.melt(d, ear, 9)
    neck = n.neck(np.stack([x.ravel(), y.ravel(), z.ravel()], 1)).reshape(x.shape)
    d = m.melt(d, neck, 14)
    d = m.melt(d, n.egg(x, y, z, (0, -42, -242), (205, 78, 104)), 34)
    return m.round_both(d, m.rect(x, z - 10, 132, 205, 40), 12)                         # cut off like a bust

def placed(name, to, *args):             # a part, moved from its own axes to the head
    pts, tris = part(name)
    q = to(pts, *args)
    A, B, C = (q[tris[:, k]] for k in range(3))
    return q, tris if (A * np.cross(B, C)).sum() > 0 else tris[:, ::-1]

def tube(pts, r):                        # round wire along a curve
    L = np.concatenate([n.smooth([p[:2] for p in pts], 10), n.smooth([(p[2], 0) for p in pts], 10)[:, :1]], 1)
    def f(x, y, z):
        best = 1e9
        for p, q in zip(L[:-1], L[1:]):
            v = q - p
            t = np.clip(((x - p[0]) * v[0] + (y - p[1]) * v[1] + (z - p[2]) * v[2]) / (v @ v), 0, 1)
            best = np.minimum(best, (x - p[0] - t * v[0]) ** 2 + (y - p[1] - t * v[1]) ** 2 + (z - p[2] - t * v[2]) ** 2)
        return np.sqrt(best) - r
    return part((f, tuple(L.min(0) - r - 1), tuple(L.max(0) + r + 1), .6))

worn = lambda p: n.band_to_head(n.unbend(p))
B = part((body, (-136, -135, -198), (136, 122, 136), 2.0))
band, saddle = placed('head_band', worn), placed('nape_saddle', worn)
collar, base = placed('neck_band', n.collar_to_head), placed('back_base', n.collar_to_head)
sides = [(placed(p, to, s), O, c, .2) for s in (1, -1) for p, to, c in
         (('side_frame', n.frame_to_head, WHITE), ('mic_cup', n.cup_to_head, MINT), ('bone_sleeve' if s > 0 else 'blank_pad', n.sleeve_to_head, MINT))]
end = n.collar_to_head(np.array([[29.0, 12.0, 3.5]]))[0]
back = saddle[0][saddle[0][:, 1].argmin()]
wire = tube([back + [0, 4, -4], back + [4, -4, -22], back + [22, -9, -50], back + [38, -2, -68], end + [14, 2, -1], end], 1.1)
scene = [(B, O, SKIN, .03), (band, O, WHITE, .25), (saddle, O, MINT, .2), (collar, O, WHITE, .25), (base, O, MINT, .2), (wire, O, BRASS, .1)] + sides

def view(yaw, pitch):                    # yaw 0 = from behind, 90 = from the right side
    a, b = np.radians(yaw), np.radians(pitch)
    Y = np.array([[np.cos(a), np.sin(a), 0], [0, 0, 1], [np.sin(a), -np.cos(a), 0]])
    return np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]]) @ Y

img = canvas(((330, 520, 480), (900, 520, 480), (1500, 330, 330), (1500, 850, 360)))
K = 2.35
side = draw(img, scene, view(84, 4), (375, 440), K)
rear = draw(img, scene, view(0, 6), (935, 440), K)

# right column: one side frame seen from the skin, opened, and the head band
def mirror(mesh): return mesh[0] * [-1, 1, 1], mesh[1][:, ::-1]
disc = lambda r, h: (lambda x, y, z: m.round_both(m.hyp(x, y) - r, m.between(z, 0, h), .2), (-r - 1, -r - 1, 0), (r + 1, r + 1, h), .3)
bone = (lambda x, y, z: m.round_both(m.rect(x, y, n.BONE[0] / 2, n.BONE[1] / 2, 1.5), m.between(z, 0, n.BONE[2]), .5), (-8, -12, 0), (8, 12, 8), .3)
pull = lambda f, dx, dy=0, dz=0: (lambda p: f(p) + [-dx, dy, dz])
inside = view(-62, 10)
open_ = draw(img, [(placed('side_frame', n.frame_to_head), O, WHITE, .2), (placed('mic_cup', pull(n.cup_to_head, 24)), O, MINT, .2),
                   (placed(disc(7, 1.2), pull(lambda p: n.cup_to_head(p + [0, 0, 2.7]), 24, -17)), O, BOARD, .3),
                   (placed('bone_sleeve', pull(n.sleeve_to_head, 22)), O, MINT, .2), (placed(bone, pull(lambda p: n.sleeve_to_head(p + [0, 0, 1]), 42)), O, GREY, .3)],
             inside, (1435, 270), 4.0)
R = view(38, 32)
centre = R @ np.array([0, -60, 3])
flat = draw(img, [(part('head_band'), O, WHITE, .25), (part('nape_saddle'), O, MINT, .2)], R, (1440 - 3.7 * centre[0], 860 + 3.7 * centre[1]), 3.7)

M = np.array
text(60, 66, 'Cauta neckband', 34, '#eafff5', 'start', 500)
text(60, 98, 'Two open bands. The upper one turns with the head and holds the sensors, the lower one carries the battery.', 19, '#8fb5a4', 'start')
caption(375, 1050, 'From the side', 'plain head and neck, not a real person')
caption(935, 1050, 'From behind', 'the wire hangs in a loose loop, so that the head can turn')
def spot(p):
    svg.append(f'<circle cx="{p[0]:.0f}" cy="{p[1]:.0f}" r="11" fill="none" stroke="#ffd48a" stroke-width="2"/>')
s_mic, s_bone = M([n.HEAD_W / 2, *n.SPOT]), M([n.HEAD_W / 2 + 6, *n.PAD])
spot(side(s_mic)); spot(side(s_bone))
note(side(s_bone), 560, 150, 'bone pad: on the jaw joint', 'middle', True)
note(side(s_mic), 530, 640, 'skin microphone:', up=False)
text(530, 662, 'soft spot under the bone', 17, '#a9cdbc')
note(side(M([20, back[1], back[2]])), 130, 215, 'saddle, under the bump')
tip = n.collar_to_head(M([[n.TIP_X, m.B_B - 3, n.ARM[-1, 1]]]))[0]
note(side(tip), 530, 860, 'open end, for the cord', up=False)
note(rear(s_mic + [2, 0, 0]), 1165, 590, 'skin microphone', 'middle', False)
note(rear(M([-n.HEAD_W / 2 - 6, *n.SPOT]) + [2, 0, 0]), 705, 590, 'second cup', 'middle', False)
note(rear(back), 935, 270, 'ridge to feel the middle')
note(rear(n.collar_to_head(M([[-20.0, -14, 9]]))[0]), 700, 960, 'battery', up=False)

caption(1440, 520, 'One side, seen from the skin', 'the same part for both ears, mirrored')
note(open_(n.sleeve_to_head(M([[0, 9.0, 0]]))[0] + [-42, 0, 0]), 1330, 210, 'bone transducer')
note(open_(n.cup_to_head(M([[8.0, 0, 3]]))[0] + [-24, 0, 0]), 1640, 460, 'soft cup with a thin neck', up=False)
note(open_(M([n.FRAME_X + 3, -44, -10.])), 1700, 215, 'click finger')
caption(1440, 1050, 'Head band, as printed', 'click positions 1 to 5 on both sides')
save(img, 'neckband.png')
