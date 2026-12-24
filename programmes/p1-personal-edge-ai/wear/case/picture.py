#!/usr/bin/env python3
"""Draws overview.png from the same shapes as make.py. Needs macOS for the text, see draw.py."""
import sys
sys.dont_write_bytecode = True
import numpy as np
import make as m
from draw import DARK, GREY, BOARD, BRASS, MINT, WHITE, canvas, caption, draw, note, part, save, svg, text, turn

# ---------- plain blocks for the bought parts ----------
def glass(x, y, z):
    r = m.hyp(x, y); return m.round_both(r - m.GLASS_R, m.between(z, 0, 1.1), .5)
def board(x, y, z):
    d = m.both(m.hyp(x, y) - m.PCB_R, m.between(z, 5.3, m.PCB_BACK))
    return m.join(d, m.both(m.hyp(x, y) - 21.5, m.between(z, 1, 5.4)),
                  m.block(x - 19.6, y, z, 4.2, 4.5, 6.8, 9.9, .6))
def fittings(x, y, z):
    d = m.join(*(m.both(m.hyp(x - a, y - b) - m.POST_R, m.between(z, 6.8, m.POST_END)) for a, b in m.POSTS))
    return m.join(d, *(m.block(x - a, y - 17.6, z, 4.2, 2, 6.8, m.CONN_TOP, .4) for a in (-6.7, 6.8)),
                  m.block(x + .2, y + 18.7, z, 10.4, 1.3, 6.8, m.HEADER_TOP, .2))
def motor(x, y, z): return m.round_both(m.rect(x, y, m.MOTOR[0] / 2, m.MOTOR[1] / 2, m.MOTOR_CORNER), m.between(z, 0, m.MOTOR[2]), .3)
def cell(x, y, z): return m.round_both(m.rect(x, y, m.BAT[0] / 2, m.BAT[1] / 2, 2), m.between(z, 0, m.BAT[2]), 1.6)
def bone(x, y, z): return m.round_both(m.rect(x, y, m.BONE[0] / 2, m.BONE[1] / 2, 2), m.between(z, 1.05, m.EAR_T + .4), .5)
def mic(x, y, z): return m.round_both(m.hyp(x, y - m.MIC_Y) - m.MIC[0] / 2, m.between(z, m.EAR_T - 3.2, m.EAR_T - .2), .4)
box = lambda f, a, b, h=.3: part((f, a, b, h))
GLASS, PCB = box(glass, (-25, -25, 0), (25, 25, 1.2)), box(board, (-24, -24, 1), (24, 24, 10))
FIT = box(fittings, (-15, -21, 6), (15, 23, 12.5))
MOTOR = box(motor, (-6, -6, 0), (6, 6, 3), .2)
CELL = box(cell, (-27, -18, 0), (27, 18, 6.5), .4)
BONE, MIC = box(bone, (-8, -11, 1), (8, 11, 10)), box(mic, (-6, -24, 4), (6, -11, 9))

def caps(outside=0.0):                   # both button caps, in their holes
    pts, tris = part('button_caps')
    k = pts[tris[:, 0], 0] < 0; out = []
    for a in m.BTN_ANGLE:
        t = tris[k]; c, s = np.cos(np.radians(a)), np.sin(np.radians(a))
        frame = np.array([[-s, c, 0], [0, 0, 1], [c, s, 0]])   # flat of the cap, up, outwards
        out.append(((pts - [-4, 0, 0]) @ frame + [c * (m.BTN_R + .25 + outside), s * (m.BTN_R + .25 + outside), m.BTN_Z], t))
    return out

# ---------- the picture ----------
img = canvas(((270, 380, 330), (740, 380, 400), (1130, 390, 280), (1530, 380, 330), (460, 890, 520), (1330, 890, 480)))
K = 6.0
O = (0, 0, 0)
def pendant(lid): return [(part('pendant_shell'), O, WHITE, .25), (part(lid), O, MINT, .2), (GLASS, O, DARK, .55)] + [(c, O, MINT, .2) for c in caps()]
to_hero = draw(img, pendant('pendant_lid'), turn(24, 14), (270, 400), K)
draw(img, [(part('back_base'), O, MINT, .2), (part('back_cover'), O, WHITE, .25)], turn(-20, -60, False), (740, 385), K)
draw(img, [(part('ear_holder'), O, WHITE, .2), (BONE, O, GREY, .3), (MIC, O, BRASS, .3)], turn(-28, 14, False), (1115, 375), K)
to_one = draw(img, pendant('pendant_lid_one_piece'), turn(-52, 12), (1500, 400), K)
gap = 44
to_ex = draw(img, [(part('pendant_shell'), O, WHITE, .25), (GLASS, (0, 0, gap), DARK, .55), (PCB, (0, 0, gap), BOARD, .2),
                   (FIT, (0, 0, gap), BRASS, .2), (MOTOR, (*m.MOTOR_AT, 2.1 * gap), BRASS, .3),
                   (part('pendant_lid'), (0, 0, 2.9 * gap), MINT, .2)] + [(c, O, MINT, .2) for c in caps(9)],
             turn(-48, 9), (190, 880), 4.8)
to_b2 = draw(img, [(part('back_base'), (0, 0, -32), MINT, .2), (CELL, (0, 0, 0), BRASS, .2), (part('back_cover'), (0, 0, 26), WHITE, .25)],
             turn(-14, -56, False), (1340, 862), 4.8)

text(60, 66, 'Cauta necklace', 34, '#eafff5', 'start', 500)
text(60, 98, 'First printable version. The four objects in the first row are drawn at the same scale.', 19, '#8fb5a4', 'start')

# cord and ear wire, fading out
svg.append('<defs><linearGradient id="up" gradientUnits="userSpaceOnUse" x1="0" y1="120" x2="0" y2="225">'
           '<stop offset="0" stop-color="#7fcfae" stop-opacity="0"/><stop offset="1" stop-color="#7fcfae"/></linearGradient></defs>')
for a, dx in zip(m.CORD_ANGLE, (22, -22)):
    p = to_hero([m.CORD_R * np.cos(np.radians(a)), m.CORD_R * np.sin(np.radians(a)), 6])
    svg.append(f'<path d="M{p[0]:.0f} {p[1]:.0f}C{p[0]:.0f} {p[1] - 40:.0f} {p[0] - dx:.0f} 170 {p[0] - 2.4 * dx:.0f} 120" stroke="url(#up)" '
               'stroke-width="9" stroke-linecap="round" fill="none"/>')

# something on the screen, lying in the plane of the glass
for to in (to_hero, to_one):
    o, ex, ey = to([0, 0, 0]), to([-1, 0, 0]), to([0, -1, 0])
    ex, ey = ex - o, ey - o
    svg.append(f'<g transform="matrix({ex[0]:.4f} {ex[1]:.4f} {ey[0]:.4f} {ey[1]:.4f} {o[0]:.1f} {o[1]:.1f})" text-anchor="middle">'
               '<circle r="19.4" fill="none" stroke="#17392c" stroke-width=".7"/>'
               '<path d="M0 -19.4A19.4 19.4 0 0 1 18.45 6" fill="none" stroke="#7fe0b8" stroke-width=".7" stroke-linecap="round"/>'
               '<text y="1.5" font-size="11" font-weight="500" fill="#eafff5">10:24</text>'
               '<text y="8" font-size="3.6" fill="#8fc7ae">Next: call at 11</text></g>')

mm = lambda v: f'{v:.0f}'
caption(270, 596, 'Pendant', f'{mm(2 * m.R_OUT)} mm wide, {m.BACK_Z:.1f} mm thick')
caption(740, 596, 'Neck piece', f'{mm(2 * m.B_A)} x {mm(2 * m.B_B)} mm, {m.B_TOP:.1f} mm thick in the middle')
caption(1130, 596, 'Ear holder', f'{m.EAR_T:.1f} mm thick, soft TPU')
caption(1500, 596, 'Option: all in one piece', f'{m.BACK_ONE:.1f} mm thick, no neck piece, smaller battery')
caption(480, 1128, 'Pendant, opened', 'board, motor and battery are drawn as plain blocks')
caption(1340, 1128, 'Neck piece, opened', 'soft base snaps into the hard cover')

M = np.array
note(to_ex(M([0, 30, 8])), 235, 680, 'ring')
note(to_ex(M([0, 24, gap])), 400, 680, 'glass and board')
note(to_ex(M([0, 6, 2.1 * gap])), 545, 734, 'vibration motor')
note(to_ex(M([-20, 6, 2.9 * gap + 3])), 850, 760, 'back lid', 'start')
note(to_ex(M([-32, -20, 8])), 350, 1064, 'button caps', up=False)
note(to_b2(M([-24, -8, 35])), 1100, 760, 'cover, PETG', 'end')
note(to_b2(M([-26.5, -17, 3])), 1100, 880, 'battery', 'end')
note(to_b2(M([-29.5, -15, -34])), 1100, 980, 'base, TPU', 'end')

save(img, 'overview.png')
