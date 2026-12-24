#!/usr/bin/env python3
"""Small renderer for the pictures: picture.py and neckband_picture.py use it. Needs numpy, and `sips` (part of macOS) for the text."""
import base64, struct, subprocess, sys, tempfile, zlib
from pathlib import Path
sys.dont_write_bytecode = True
import numpy as np
import make as m

W, H, S = 1800, 1200, 2                  # picture size, and how much finer it is drawn
BG = np.array([0x06, 0x12, 0x0d]) / 255
MINT, WHITE = (.60, .90, .77), (.90, .96, .93)
BOARD, BRASS = (.13, .33, .40), (.80, .72, .50)
DARK, GREY = (.035, .055, .05), (.30, .36, .34)
LIGHT = np.array([-.42, .62, .85]) / np.linalg.norm([-.42, .62, .85])   # right, up, towards the viewer

def turn(yaw, pitch, front=True):
    """Rows: right, up, towards the viewer. front=True looks at the glass, or at the outer face of the back piece."""
    a, b = np.radians(yaw), np.radians(pitch)
    base = np.diag([-1., 1, -1]) if front else np.eye(3)
    Y = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    P = np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]])
    return P @ Y @ base

def raster(x, y, z, tris, w, h):
    """Nearest triangle for each pixel: depth, triangle number, weights."""
    depth, who = np.full(w * h, -1e9), np.full(w * h, -1, np.int64)
    wa, wb = np.zeros(w * h), np.zeros(w * h)
    X, Y, Z = x[tris], y[tris], z[tris]
    area = (X[:, 1] - X[:, 0]) * (Y[:, 2] - Y[:, 0]) - (X[:, 2] - X[:, 0]) * (Y[:, 1] - Y[:, 0])
    x0, y0 = np.floor(X.min(1)).astype(int), np.floor(Y.min(1)).astype(int)
    size = np.maximum(X.max(1) - x0, Y.max(1) - y0)
    seen = area < -1e-9                  # the picture's y runs down, so front faces turn the other way
    low = 0
    for s in (3, 6, 12, 24, 48):
        k = np.flatnonzero(seen & (size >= low) & (size < s)); low = s
        for part in np.array_split(k, max(1, len(k) * s * s // 6_000_000 + 1)):
            if not len(part): continue
            gy, gx = np.mgrid[0:s + 1, 0:s + 1]
            px, py = x0[part, None] + gx.ravel(), y0[part, None] + gy.ravel()
            A, B = X[part], Y[part]
            u = ((px - A[:, [0]]) * (B[:, [2]] - B[:, [0]]) - (A[:, [2]] - A[:, [0]]) * (py - B[:, [0]])) / area[part, None]
            v = ((A[:, [1]] - A[:, [0]]) * (py - B[:, [0]]) - (px - A[:, [0]]) * (B[:, [1]] - B[:, [0]])) / area[part, None]
            ok = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (px >= 0) & (px < w) & (py >= 0) & (py < h)
            d = Z[part, 0, None] * (1 - u - v) + Z[part, 1, None] * u + Z[part, 2, None] * v
            t = np.broadcast_to(part[:, None], ok.shape)[ok]
            i, d, u, v = (py * w + px)[ok], d[ok], u[ok], v[ok]
            order = np.argsort(d); i, d, u, v, t = i[order], d[order], u[order], v[order], t[order]
            new = d > depth[i]; i, d, u, v, t = i[new], d[new], u[new], v[new], t[new]
            depth[i], who[i], wa[i], wb[i] = d, t, u, v      # sorted, so the nearest one is written last
    return depth.reshape(h, w), who.reshape(h, w), wa.reshape(h, w), wb.reshape(h, w)

def blur(a, r):
    for ax in (0, 1):
        c = np.cumsum(np.pad(a, [(r + 1, r) if k == ax else (0, 0) for k in (0, 1)], mode='edge'), ax)
        n = a.shape[ax]
        a = (np.take(c, range(2 * r + 1, 2 * r + 1 + n), ax) - np.take(c, range(n), ax)) / (2 * r + 1)
    return a

cache = {}
def part(name):
    if name not in cache:
        f, lo, hi, h, _ = m.PARTS[name] if isinstance(name, str) else (*name, None)
        cache[name] = m.mesh(f, lo, hi, h)
    return cache[name]

def draw(img, items, R, at, scale):
    """items: (mesh, move, colour, shine). One group shares one view, one depth and one shadow."""
    P, T, N, C, G, base = [], [], [], [], [], 0
    for (pts, tris), move, colour, shine in items:
        q = pts + np.array(move, float)
        cr = np.cross(q[tris[:, 1]] - q[tris[:, 0]], q[tris[:, 2]] - q[tris[:, 0]])
        n = np.stack([np.bincount(tris.ravel(), np.repeat(cr[:, k], 3), len(q)) for k in range(3)], 1)
        P.append(q); N.append(n / (np.linalg.norm(n, axis=1)[:, None] + 1e-12)); T.append(tris + base); base += len(q)
        C.append(np.tile(colour, (len(q), 1))); G.append(np.full(len(q), shine))
    P, T, N, C, G = np.concatenate(P) @ R.T, np.concatenate(T), np.concatenate(N) @ R.T, np.concatenate(C), np.concatenate(G)
    k = scale * S
    depth, who, u, v = raster(at[0] * S + P[:, 0] * k, at[1] * S - P[:, 1] * k, P[:, 2], T, W * S, H * S)
    ys, xs = np.nonzero(who >= 0)
    t, wt = T[who[ys, xs]], np.stack([1 - u[ys, xs] - v[ys, xs], u[ys, xs], v[ys, xs]], 1)[:, :, None]
    pos, n, col, shine = (P[t] * wt).sum(1), (N[t] * wt).sum(1), (C[t] * wt).sum(1), (G[t] * wt[:, :, 0]).sum(1)
    n /= np.linalg.norm(n, axis=1)[:, None] + 1e-12
    # shadow: look from the lamp, keep what is nearest to it
    a = np.cross([0, 1, 0], LIGHT); a /= np.linalg.norm(a); b = np.cross(LIGHT, a)
    L = np.stack([a, b, LIGHT]); Q = P @ L.T
    mn, res = Q[:, :2].min(0) - 1, 5.0
    w, h = (np.ptp(Q[:, :2], axis=0) * res + 2 * res + 4).astype(int)
    lamp = raster((Q[:, 0] - mn[0]) * res, h - 1 - (Q[:, 1] - mn[1]) * res, Q[:, 2], T, w, h)[0]
    q = (pos + n * 0.35) @ L.T
    lx, ly = ((q[:, 0] - mn[0]) * res).astype(int), (h - 1 - (q[:, 1] - mn[1]) * res).astype(int)
    facing = np.clip(n @ LIGHT, .12, 1)
    slack = 0.3 + 0.9 * np.sqrt(1 - facing ** 2) / facing      # more room where the light only grazes
    lit = np.zeros(len(q))
    for dx in range(-3, 4):
        for dy in range(-3, 4):
            lit += lamp[np.clip(ly + dy, 0, h - 1), np.clip(lx + dx, 0, w - 1)] < q[:, 2] + slack
    lit /= 49
    # soft dark in corners: how much lies in front of the neighbourhood
    y0, y1, x0, x1 = max(ys.min() - 60, 0), ys.max() + 60, max(xs.min() - 60, 0), xs.max() + 60
    D = depth[y0:y1, x0:x1]; mask = D > -1e8; D = np.where(mask, D, 0.)
    dark = np.zeros(len(ys))
    for r in (int(1.2 * k), int(3.5 * k)):
        near = blur(D, r) / np.maximum(blur(mask.astype(float), r), 1e-3)
        dark += np.clip((near[ys - y0, xs - x0] - pos[:, 2]) / (r / k) - .05, 0, 1.2) * .38
    half = LIGHT + [0, 0, 1]; half /= np.linalg.norm(half)
    key = np.clip(n @ LIGHT, 0, 1) * (.15 + .85 * lit)
    sky = .5 + .5 * n[:, 1]
    rim = np.clip(1 - n[:, 2], 0, 1) ** 3
    c = col * ((.17 + .20 * sky) * (1 - np.clip(dark, 0, .75)) + .66 * key + .08 * rim)[:, None]
    c += (shine * np.clip(n @ half, 0, 1) ** 40 * lit)[:, None]
    img[ys, xs] = np.clip(c, 0, 1)
    return lambda p: np.array([at[0] + (R @ p)[0] * scale, at[1] - (R @ p)[1] * scale])   # mm to picture

# ---------- text ----------
svg = []
def text(x, y, t, size=21, fill='#dff5ea', anchor='middle', weight=400):
    svg.append(f'<text x="{x:.0f}" y="{y:.0f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}">{t}</text>')
def note(p, x, y, t, anchor='middle', up=True):       # thin line from a point on the part to its label
    ex, ey = (x, y + (7 if up else -20)) if anchor == 'middle' else (x + (8 if anchor == 'end' else -8), y - 6)
    svg.append(f'<path d="M{p[0]:.0f} {p[1]:.0f}L{ex} {ey}" stroke="#7fbfa3" stroke-width="1.2" fill="none" opacity=".75"/>'
               f'<circle cx="{p[0]:.0f}" cy="{p[1]:.0f}" r="2.6" fill="#9fe6c5"/>')
    text(x, y, t, 17, '#a9cdbc', anchor)
def caption(x, y, name, line): text(x, y, name, 23, '#eafff5', 'middle', 500); text(x, y + 27, line, 17, '#8fb5a4')

def canvas(glows):                       # dark background with soft light behind each object
    img = np.broadcast_to(BG, (H * S, W * S, 3)).copy()
    gy, gx = np.mgrid[0:H * S, 0:W * S] / S
    for cx, cy, r in glows:
        img += np.array([.010, .032, .023]) * np.clip(1 - np.hypot(gx - cx, (gy - cy) * 1.25) / r, 0, 1)[..., None] ** 1.5
    return img

def save(img, name):
    img = np.clip(img, 0, 1).reshape(H, S, W, S, 3).mean((1, 3)) ** .94
    rgb = (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)
    raw = b''.join(b'\0' + rgb[i].tobytes() for i in range(H))
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))
    page = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" height="{H}" '
            f'font-family="Avenir Next, Helvetica Neue, Helvetica"><image width="{W}" height="{H}" '
            f'xlink:href="data:image/png;base64,{base64.b64encode(png).decode()}"/>' + ''.join(svg) + '</svg>')
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / 'picture.svg'
        f.write_text(page)
        subprocess.run(['sips', '-s', 'format', 'png', str(f), '--out', str(m.HERE / name)], check=True, capture_output=True)
    print(name)
