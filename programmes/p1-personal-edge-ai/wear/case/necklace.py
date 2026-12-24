#!/usr/bin/env python3
"""Cauta necklace, the chosen design: one pendant on your own chain, with the battery inside. A thin wire follows the chain
to the back of the neck and goes up to one ear. Uses the tools in make.py.

    python3 necklace.py        build the parts, check that everything fits, and how long the wire must be

Also needed, unchanged: button_caps.stl and ear_holder.stl from make.py.
Marks behind the numbers: published / read from drawing / assumed, measure / design (see make.py). Same axes as the pendant there.
"""
import time
from multiprocessing import Pool
import numpy as np
import make as m
import neckband as n
from make import hyp, cut, both, join, melt, round_both, between, rect

# ---------- your battery: stands behind the board, on a plate that is screwed to it ----------
BAT = (30.5, 44.0, 9.4)    # published on the label of the author's 1100 mAh battery. SETS THE THICKNESS
BAT_END = 0.8              # assumed, measure: room for the bend of its wires, together at top and bottom
BAT_SWELL = 0.6            # design: free space above it, it must never be squeezed
SEAT = m.HEADER_TOP + 0.2  # design: the plate ends just above the 8-pin socket
DEEP = SEAT + BAT[2] + BAT_SWELL + m.FACE
MOTOR_UP = (17.25, -8.6)   # design: the motor stands on its edge beside the battery
PLUG = (5.8, 13.5, 6.0)    # assumed, measure: the battery's JST-PH plug pushed into the socket of the adapter lead
PLUG_AT = (18.7, 4.4)      # design
CORNER = 2.6               # design: rounding of the back

# ---------- slimmer option: a small battery between the sockets, not on top of them ----------
CELL = (34.0, 26.0, 6.5)   # published, largest size of one 602530 cell with its protection circuit, 400 to 500 mAh. SETS THE THICKNESS
CELL_AT = (0.0, 1.7)       # design: 0.9 below the SPK and BAT sockets, 3.6 away from the antenna at the left edge
CELL_Z = 10.1              # design: just above the USB-C port (9.9)
SWELL = 0.4                # design: free space above the cell, on top of its largest size
BACK = CELL_Z + CELL[2] + SWELL + m.FACE
MOTOR_AT = (0.0, -17.9)    # design: above the 8-pin socket, beside the battery

# ---------- your chain goes through the top, so nothing else is seen ----------
TUNNEL = (4.8, 4.2)        # assumed, measure: free height and depth. The small ring at the end of the chain must pass, not the clasp
TUNNEL_Y, TUNNEL_Z = 27.4, 7.7
WIRE = 1.6                 # assumed, measure: thickness of the ear wire
CHAIN = 2.0                # assumed, measure: thickness of the chain

def shell(x, y, z):
    r = hyp(x, y)
    d = m.pebble(x, y, z, BACK)
    top = TUNNEL_Y + TUNNEL[0] / 2 + 1.3
    crest = round_both(rect(x, y - top + 9, 8.5, 9, 5), between(z, TUNNEL_Z - TUNNEL[1] / 2 - 1.2, m.SPLIT_Z), 1.0)
    d = np.maximum(melt(d, crest, 4.0), z - m.SPLIT_Z)
    ledge = both(23.4 - r, m.LEDGE_Z - z, (23.4 - r + z - (m.LEDGE_Z + 1.2)) / 2 ** .5)
    ledge = cut(ledge, np.abs(x) - 6.0, both(np.abs(y) - 5.2, -x))
    inner = cut(m.room(x, y, z, BACK), both(23.9 - y, between(z, 4.6, 9.7)))                     # a wall between the board and the chain
    d = cut(d, np.maximum(inner, -ledge), m.usb_hole(x, y, z))
    wide = np.minimum(.3 * np.maximum(np.abs(x) - 5.5, 0), .4)                                     # soft mouths, so the chain does not rub
    d = cut(d, rect(y - TUNNEL_Y, z - TUNNEL_Z, TUNNEL[0] / 2, TUNNEL[1] / 2, 2.0) - wide)
    d = cut(d, both(hyp(x + 4, z - TUNNEL_Z) - WIRE / 2 - .2, 20 - y, y - TUNNEL_Y))  # the ear wire comes out inside the tunnel
    for a in m.BTN_ANGLE:
        o, c = m.turned(x, y, a)
        d = cut(d, np.maximum(hyp(c, z - m.BTN_Z) - 2.0, -o))
    for a in m.MIC_ANGLE:
        for k in (-8, 0, 8):
            o, c = m.turned(x, y, a + k)
            d = cut(d, np.maximum(hyp(c, z - 8.8) - 0.8, -o))
    return d

def slim_lid(x, y, z):
    d, top = m.lid(x, y, z, BACK), BACK - m.FACE
    near = rect(x - CELL_AT[0], y - CELL_AT[1], CELL[0] / 2 + .3, CELL[1] / 2 + .3, 1.0)
    fence = both(between(near, 0, .9), between(z, top - 2.5, top + .5), 7 - np.abs(x), hyp(x, y) - 23.4)      # keeps the battery in place
    q = hyp(x - MOTOR_AT[0], y - MOTOR_AT[1]) - m.MOTOR[0] / 2 - .15
    cup = both(between(q, 0, 1.0), between(z, top - 2.3, top + .5), y + 14.2, hyp(x, y) - 24, np.where(np.abs(x) < 1.2, y + 99, -9))
    return join(d, cut(both(fence, m.pebble(x, y, z, BACK) + .3), m.usb_hole(x, y, z)), both(cup, m.pebble(x, y, z, BACK) + .3))

def plate(x, y, z):                        # screwed to the three posts, holds board and ring together, keeps the chips off the battery
    r = hyp(x, y)
    d = join(both(r - 24.45, between(z, m.POST_END, SEAT)), round_both(r - m.R_OUT, between(z, m.SPLIT_Z, SEAT), .3))
    lip = both(between(r, 23.1, 24.3), np.abs(y) - 7.7, between(z, SEAT - .5, SEAT + 3.2))                    # the back clicks onto these two
    d = join(d, lip, both(hyp(r - 24.3, z - SEAT - 1.7) - .5, np.abs(y) - 7.0))
    for x0, x1, y0, y1 in ((-11.5, -2.0, 15.1, 19.9), (2.4, 11.5, 15.1, 19.9), (-11.1, 10.7, -20.6, -16.9)):  # windows for the three sockets
        d = cut(d, rect(x - (x0 + x1) / 2, y - (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2, .6))
    a, b = np.array([9.0, 17.0]), np.array([17.4, 12.6]); v = b - a                                           # way for the adapter lead, from BAT to the side
    t = np.clip(((x - a[0]) * v[0] + (y - a[1]) * v[1]) / (v @ v), 0, 1)
    d = cut(d, hyp(x - a[0] - t * v[0], y - a[1] - t * v[1]) - 1.7)
    d = cut(d, both(rect(x - MOTOR_UP[0], y - MOTOR_UP[1], 1.8, 5.3, .5), SEAT - .7 - z))                      # the motor stands in here
    for px, py in m.POSTS:
        q = hyp(x - px, y - py)
        d = cut(d, q - 1.15, (q - (2.1 - (SEAT - z))) / 2 ** .5)                                              # countersunk M2 x 5
    return cut(d, m.usb_hole(x, y, z))

def outline(x, y, grow=0.0):               # round like the screen, with four soft corners where the battery needs them
    half = [BAT[0] / 2 + .3 + m.SIDE, (BAT[1] + BAT_END) / 2 + .3 + m.SIDE]
    return hyp(x, y) - m.R_OUT - grow, rect(x, y, half[0] + grow, half[1] + grow, 2.4 + grow)

def back(x, y, z):
    r = hyp(x, y)
    d = round_both(melt(*outline(x, y), 5.0), z - DEEP, CORNER)
    d = np.maximum(d, (SEAT + .02 - z - 1.1 * np.maximum(r - m.R_OUT - .12, 0)) / 1.5)     # the corners grow softly out of the ring, no supports needed
    d = np.maximum(d, SEAT - 1.4 - z)
    inside = np.minimum(*outline(x, y, -m.SIDE))
    d = cut(d, both(inside, SEAT - z, round_both(inside, z - (DEEP - m.FACE), 1.2)))
    return cut(d, both(hyp(r - 24.3, z - SEAT - 1.7) - .62, np.abs(y) - 8.0))               # groove for the click

def nape_clip(x, y, z):                    # soft bead at the back: holds the wire to the chain. x along the chain, y up, z away from the skin
    d = round_both(rect(x, y, 7.5, 4.6, 3.0), between(z, 0, 5.2), 1.4)
    def groove(a, b, r): return join(hyp(a, z - 2.5) - r, both(np.abs(a) - r * .62, 2.5 - z)) if b is None else both(join(hyp(a, z - 2.5) - r, both(np.abs(a) - r * .62, 2.5 - z)), b)
    d = cut(d, groove(y + 2.0, None, CHAIN / 2 + .1))
    return cut(d, groove(y - 1.9, x - .7, WIRE / 2 - .05), groove(x, 1.2 - y, WIRE / 2 - .05))    # comes along the chain, leaves upwards

NAME = {
    'necklace_shell': (shell, (-27, -27, 0), (27, 32, 11), 0.285, m.FLIP),
    'necklace_plate': (plate, (-27, -27, 10), (27, 27, 17), 0.27, m.KEEP),
    'necklace_back': (back, (-27, -27, 10), (27, 27, DEEP), 0.29, m.FLIP),
    'necklace_slim_lid': (slim_lid, (-27, -27, 9), (27, 27, BACK), 0.29, m.FLIP),
    'nape_clip': (nape_clip, (-8, -5, 0), (8, 5, 5.2), 0.16, m.KEEP),
}
m.PARTS.update(NAME)


# ================= does everything fit? =================
def wall_middle():                         # points in the middle of the back's side wall, all around
    a, z = (v.ravel() for v in np.meshgrid(np.linspace(0, 2 * np.pi, 721), np.arange(SEAT + .3, DEEP - 3, .4)))
    lo, hi = np.full(a.shape, 15.0), np.full(a.shape, 35.0)
    for _ in range(40):
        mid = (lo + hi) / 2; k = np.minimum(*outline(mid * np.cos(a), mid * np.sin(a), -m.SIDE / 2)) < 0
        lo, hi = np.where(k, mid, lo), np.where(k, hi, mid)
    return lo * np.cos(a), lo * np.sin(a), z

def fits():
    case = lambda x, y, z: join(shell(x, y, z), slim_lid(x, y, z))
    (cx, cy), (L, W, T) = CELL_AT, CELL
    cell = m.points(cx - L / 2, cx + L / 2, cy - W / 2, cy + W / 2, CELL_Z, CELL_Z + T)
    away = lambda x0, x1, y0, y1, z1: lambda x, y, z: np.sqrt(sum(np.maximum(np.maximum(a - v, v - b), 0) ** 2 for v, a, b in ((x, x0, x1), (y, y0, y1), (z, 6.9, z1))))
    tests = {
        'glass': (case, m.disc(0, 0, m.GLASS_R, 0.5, m.GLASS_BACK)),
        'circuit board': (case, m.disc(0, 0, m.PCB_R, 5.3, m.PCB_BACK)),
        'USB-C port': (case, m.points(15.4, m.USB_X, -4.5, 4.5, m.PCB_BACK, 9.9)),
        'SPK and BAT sockets': (case, np.concatenate([m.points(-11, -2.4, 15.6, 19.6, m.PCB_BACK, m.CONN_TOP), m.points(2.8, 11, 15.6, 19.6, m.PCB_BACK, m.CONN_TOP)], 1)),
        '8-pin socket': (case, m.points(-10.6, 10.2, -20.1, -17.4, m.PCB_BACK, m.HEADER_TOP)),
        'battery': (case, cell),
        'battery to USB-C': (away(15.4, 23.8, -4.5, 4.5, 9.9), cell),
        'battery to SPK, BAT': (away(-11, 11, 15.6, 19.6, m.CONN_TOP), cell),
        'battery to 8-pin socket': (away(-10.6, 10.2, -20.1, -17.4, m.HEADER_TOP), cell),
        'battery to antenna': (away(-22.8, -20.6, -2.5, 4.2, 8.5), cell),
        'motor': (case, m.disc(*MOTOR_AT, m.MOTOR[0] / 2, BACK - m.FACE - m.MOTOR[2], BACK - m.FACE - .5)),
        'motor to 8-pin socket': (lambda x, y, z: z - m.HEADER_TOP, m.disc(*MOTOR_AT, 1, BACK - m.FACE - m.MOTOR[2], BACK - m.FACE)),
        'motor to battery': (away(-L / 2, L / 2, cy - W / 2, cy + W / 2, 99), m.disc(*MOTOR_AT, m.MOTOR[0] / 2, 12, 15)),
        'shell against lid': (lambda *p: both(shell(*p), slim_lid(*p)), m.points(-27, 27, -27, 27, 9.8, m.SPLIT_Z - .01, .25)),
    }
    full = lambda x, y, z: join(shell(x, y, z), plate(x, y, z), back(x, y, z))
    hx, hy = BAT[0] / 2, BAT[1] / 2
    bat = m.points(-hx, hx, -hy, hy, SEAT + .3, SEAT + BAT[2])
    motor = m.points(MOTOR_UP[0] - 1.5, MOTOR_UP[0] + 1.5, MOTOR_UP[1] - 5, MOTOR_UP[1] + 5, SEAT - .5, SEAT + 9.4)
    plug = m.points(*(PLUG_AT[0] + PLUG[0] / 2 * k for k in (-1, 1)), *(PLUG_AT[1] + PLUG[1] / 2 * k for k in (-1, 1)), SEAT + .3, SEAT + .3 + PLUG[2])
    big = {
        'circuit board': (full, tests['circuit board'][1]), 'USB-C port': (full, tests['USB-C port'][1]),
        'SPK and BAT sockets': (full, tests['SPK and BAT sockets'][1]), '8-pin socket': (full, tests['8-pin socket'][1]),
        'battery': (full, bat), 'battery, swollen': (back, m.points(1 - hx, hx - 1, 1 - hy, hy - 1, SEAT + 1, SEAT + BAT[2] + BAT_SWELL - .02)),
        'motor': (full, motor), 'plug': (full, plug), 'plug to motor': (away(*(MOTOR_UP[0] + k for k in (-1.5, 1.5)), *(MOTOR_UP[1] + k for k in (-5, 5)), 99), plug),
        'battery to antenna': (away(-22.8, -20.6, -2.5, 4.2, 8.5), bat),
        'ring against plate': (lambda *p: both(shell(*p), plate(*p)), m.points(-27, 27, -27, 27, 9.8, m.SPLIT_Z - .01, .25)),
        'back, thinnest wall': (lambda x, y, z: -back(x, y, z) * 2, wall_middle()),
        'plate against back': (lambda *p: both(plate(*p), back(*p)), m.points(-27, 27, -27, 27, 10.8, 17, .25)),
        'ring against back': (lambda *p: both(shell(*p), back(*p)), m.points(-29, 29, -29, 32, 9, 14, .3)),
    }
    for title, group in (('With your battery', big), ('Slimmer option', tests)):
        print(f'{title}: smallest distance in mm (below 0 = collision):')
        for k, (f, p) in group.items(): print(f'  {k:24s} {f(*p).min():6.2f}')


# ================= how long must the wire be? =================
EAR_AT = (-15.0, 0.0)                      # design: middle of the ear holder, forward and up from the ear hole
def ear_to_head(p, side=1): return np.stack([side * (n.HEAD_W / 2 - 3 + m.EAR_T + .4 - p[:, 2]), EAR_AT[0] + p[:, 0], EAR_AT[1] + p[:, 1]], 1)
TIP = ear_to_head(np.array([[0, m.MIC_Y - m.MIC[0] / 2, 2.1]]))
NAPE = n.LOW + np.array([0, -n.AXIS[2], n.AXIS[1]]) * (n.NECK[1] / 2 - 4)     # the chain at the back of the neck

def reach(**q):
    """Shortest way for the wire over the skin of the neck, from the back to the ear: around a tube, and up."""
    e, back = n.pose(**q)(TIP)[0], np.array([0, -n.AXIS[2], n.AXIS[1]])
    v, w = e - n.LOW, NAPE - n.LOW
    up = v @ n.AXIS - w @ n.AXIS
    angle = np.arctan2(v @ [1, 0, 0], v @ back)
    r = (n.NECK[0] + n.NECK[1]) / 4
    around = abs(angle) * r + max(0, np.hypot(v @ [1, 0, 0], v @ back) - r) * .3
    return max(np.hypot(around, up), np.linalg.norm(e - NAPE))

def moves():
    ways = {'rest': {}, 'turn 70 to the wire': dict(turn=-70), 'turn 70 away': dict(turn=70), 'nod 50': dict(up=-50), 'look up 60': dict(up=60),
            'tilt 35 to the wire': dict(side=35), 'tilt 35 away': dict(side=-35), 'turn 70 away, nod 40': dict(turn=70, up=-40), 'turn 70 back, nod 40': dict(turn=-70, up=-40)}
    long = {k: reach(**q) for k, q in ways.items()}
    print('Way from the back of the neck to the ear in mm:')
    for k, v in long.items(): print(f'  {k:24s} {v:5.0f}   {v - long["rest"]:+4.0f}')
    print(f'  The wire needs {max(long.values()) - long["rest"]:.0f} mm more than at rest; {(max(long.values()) - long["rest"]) * 1.3:.0f} with 30 % to spare')

if __name__ == '__main__':
    t0 = time.time()
    with Pool() as pool:
        for line in pool.imap(m.build, NAME): print(line, flush=True)
    print(f'Pendant: {2 * m.R_OUT:.1f} wide, {m.R_OUT + TUNNEL_Y + TUNNEL[0] / 2 + 1.3:.1f} high with the crest, {DEEP:.1f} thick with your battery, {BACK:.1f} with the small one; the four corners behind the screen stand out {hyp(BAT[0] / 2 - .9, (BAT[1] + BAT_END) / 2 - .9) + 2.4 - m.R_OUT:.1f} mm')
    fits(); moves()
    print(f'{time.time() - t0:.0f} s')
