"""
Low poly enchanting table for the bird game, generated from code in Blender.

    pip install bpy
    python build_enchant_table.py --out out                     # .glb + .blend
    python build_enchant_table.py --out out --render front

The front looks to -Y and +Z is up. The .glb is exported in studs (x3), so the
table top ends up about 3 studs high. Four meshes:
  Table   everything that does not glow
  Egg     crystal egg and its shards (separate, so that it can float and spin)
  Runes   glowing signs       Flames  candle flames
"""
import argparse
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "canoe"), os.path.join(HERE, "..", "ice_net")]
import build_canoe as kit
import build_ice_net as base

TAU = math.tau
STUDS = 3.0
UP, DOWN = np.array([0, 0, 1.0]), np.array([0, 0, -1.0])
rnd = random.Random(5)

# Atlas rows (sRGB). Feather rows hold (root, tip); swatches hold (dark, light).
kit.TONES = {
    "bark": (0.40, 0.25, 0.155), "rim": (0.50, 0.29, 0.15), "top": (0.70, 0.48, 0.28), "stone": (0.50, 0.53, 0.60),
    "blue": ((0.07, 0.17, 0.50), (0.36, 0.78, 0.98)), "purple": ((0.24, 0.10, 0.48), (0.80, 0.55, 0.98)),
    "gold": (0.93, 0.67, 0.22), "misc": None,
}
kit.MISC = {
    "gold": ((0.62, 0.38, 0.10), (1.00, 0.84, 0.40)), "paper": ((0.80, 0.72, 0.56), (0.98, 0.95, 0.86)),
    "leather": ((0.36, 0.09, 0.12), (0.66, 0.20, 0.20)), "ink": ((0.05, 0.06, 0.13), (0.20, 0.22, 0.36)),
    "wax": ((0.84, 0.74, 0.58), (1.00, 0.96, 0.86)), "cloth": ((0.13, 0.08, 0.36), (0.35, 0.22, 0.70)),
    "crystal": ((0.36, 0.16, 0.76), (0.86, 0.66, 1.00)), "egg": ((0.10, 0.52, 0.96), (0.74, 0.30, 0.98)),
}
kit.ROWS, kit.SWATCH = list(kit.TONES), list(kit.MISC)
RUNE, FLAME = (0.35, 0.86, 1.0), (1.0, 0.62, 0.16)


def atlas(folder):
    size, h = kit.TEX, kit.ROW_H
    rng = np.random.default_rng(4)
    fx, fy = np.meshgrid(np.fft.fftfreq(size) * size, np.fft.fftfreq(size) * size)

    def noise(stretch, lo, hi):
        f = np.hypot(fx * stretch, fy)
        n = np.fft.ifft2(np.where((f > lo) & (f < hi), 1 / np.maximum(f, 1), 0) * np.exp(1j * rng.uniform(0, TAU, (size, size)))).real
        return n / n.std()

    grain, lines = noise(14, 6, 90), np.clip(1 - np.abs(noise(14, 8, 60)) * 5.5, 0, 1)
    blot, speck = noise(1, 3, 30), noise(1, 30, 200)
    px = np.ones((size, size, 4), np.float32)
    y, u = (np.arange(h) + 0.5) / h, (np.arange(size) + 0.5) / size
    edge = (0.90 + 0.12 * y + 0.22 * np.clip((y - 0.90) / 0.08, 0, 1) - 0.32 * np.clip((0.12 - y) / 0.10, 0, 1))[:, None]
    for i, (name, tone) in enumerate(kit.TONES.items()):
        r = slice(i * h, (i + 1) * h)
        if name == "misc":
            w = size // len(kit.SWATCH)
            for k, sw in enumerate(kit.SWATCH):
                lo, hi = map(np.array, kit.MISC[sw])
                px[r, k * w:(k + 1) * w, :3] = (lo + (hi - lo) * y[:, None])[:, None]
        elif name in ("blue", "purple"):
            lo, hi = map(np.array, tone)
            c = lo + (hi - lo) * (u ** 1.35)[None, :, None]
            off = np.abs(y - 0.5)[:, None]
            barbs = 1 - 0.20 * (np.sin((u[None] * 17 - off * 5.0) * TAU) > 0.72)
            rib = 1 + 0.55 * np.clip(1 - off / 0.05, 0, 1)
            px[r, :, :3] = c * (barbs * rib * (1.08 - 0.45 * off))[..., None]
        elif name == "stone":
            px[r, :, :3] = np.array(tone) * ((1 + 0.07 * blot[r] + 0.035 * speck[r]) * (0.5 + 0.5 * edge))[..., None]
        elif name == "gold":
            px[r, :, :3] = np.array(tone) * (0.72 + 0.50 * np.sin(y * math.pi)[:, None] + 0.03 * grain[r])[..., None]
        else:
            px[r, :, :3] = np.array(tone) * ((1 + 0.075 * grain[r] - 0.20 * lines[r]) * edge)[..., None]
    px[..., :3] = np.clip(px[..., :3], 0, 1)
    im = bpy.data.images.new("EnchantTable_Color", size, size)
    im.pixels.foreach_set(px.ravel())
    im.filepath_raw, im.file_format = os.path.join(folder, "enchant_table_color.png"), "PNG"
    im.save()
    im.pack()
    return im


# --------------------------------------------------------------------------
# Shapes, all on top of kit.Mesh (faces know which way they must look)
# --------------------------------------------------------------------------
def flat(sw, n, k=0.6):
    return [kit.swatch_uv(sw, k)] * n


def spin(m, prof, sides, at=(0, 0, 0), tone=None, sw=None, squash=1.0, lobe=None, turn=0.0, tilt=None):
    """Solid of revolution around Z. prof: (radius, z) from bottom to top."""
    rings = []
    for q, (r, z) in enumerate(prof):
        a = np.arange(sides) / sides * TAU + turn
        rr = r * (1 + (lobe[1][q] * np.cos(lobe[0] * a) if lobe else 0))
        p = np.stack([rr * np.cos(a), rr * np.sin(a) * squash, np.full(sides, z)], -1)
        if tilt is not None:
            p = p @ np.array(tilt).T
        rings.append(p + np.array(at))
    axis = np.array(tilt) @ UP if tilt is not None else UP
    zs = [z for _, z in prof]
    span = max(zs) - min(zs) or 1
    for q in range(len(prof) - 1):
        (r0, z0), (r1, z1) = prof[q], prof[q + 1]
        c = (rings[q].mean(0) + rings[q + 1].mean(0)) / 2
        for i in range(sides):
            j = (i + 1) % sides
            pts = [rings[q][i], rings[q][j], rings[q + 1][j], rings[q + 1][i]]
            rad = np.mean(pts, 0) - c
            rad /= np.linalg.norm(rad) + 1e-9
            out = rad * (z1 - z0) - axis * (r1 - r0)
            if sw:
                k0, k1 = 0.12 + 0.8 * (z0 - min(zs)) / span, 0.12 + 0.8 * (z1 - min(zs)) / span
                uv = [kit.swatch_uv(sw, k0)] * 2 + [kit.swatch_uv(sw, k1)] * 2
            elif tone == "stone":
                uv = [((i + e) * 0.09, kit.uv_v(tone, k)) for e, k in ((0, .1), (1, .1), (1, .95), (0, .95))]
            else:                                 # grain runs upwards
                uv = [(0.21 * i + z * 0.45, kit.uv_v(tone, k)) for z, k in ((z0, 0), (z0, 1), (z1, 1), (z1, 0))]
            m.face(pts, uv, out)
    return rings


def lid(m, ring, tone=None, sw=None, out=UP, k=0.8):
    c = ring.mean(0)
    uv = flat(sw, len(ring), k) if sw else [(p[0] * 0.4, kit.uv_v(tone, 0.5 + 0.42 * (p[1] - c[1]) / (np.ptp(ring[:, 1]) / 2 + 1e-9))) for p in ring]
    m.face(list(ring), uv, out)


def tube(m, path, radius, sides, tone=None, sw=None, closed=False, caps=True):
    p = np.asarray(path, float)
    r = np.broadcast_to(np.asarray(radius, float), (len(p),))
    t, n, b = base.frames(p, closed)
    a = np.arange(sides) / sides * TAU
    ring = p[:, None] + r[:, None, None] * (np.cos(a)[None, :, None] * n[:, None] + np.sin(a)[None, :, None] * b[:, None])
    u = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]) * 0.45
    for q in range(len(p) if closed else len(p) - 1):
        q1 = (q + 1) % len(p)
        u1 = u[q1] if q1 else u[-1] + 0.05
        for i in range(sides):
            j = (i + 1) % sides
            pts = [ring[q][i], ring[q1][i], ring[q1][j], ring[q][j]]
            uv = flat(sw, 4, 0.35 + 0.4 * (i % 2)) if sw else [(u[q], kit.uv_v(tone, i / sides)), (u1, kit.uv_v(tone, i / sides)),
                                                               (u1, kit.uv_v(tone, (i + 1) / sides)), (u[q], kit.uv_v(tone, (i + 1) / sides))]
            m.face(pts, uv, np.mean(pts, 0) - (p[q] + p[q1]) / 2)
    if caps and not closed:
        for e, s in ((0, -1), (-1, 1)):
            m.face(list(ring[e]), flat(sw, sides, 0.5) if sw else [(0.1, kit.uv_v(tone, 0.5))] * sides, t[e] * s)


def feather(m, root, ang, length, width, place, normal, row=None, sw=None, depth=0.0, thick=0.03, bend=0.0):
    """Leaf shaped blade with a raised rib. place(x, z, depth) puts it in space."""
    d, s = np.array([math.cos(ang), math.sin(ang)]), np.array([-math.sin(ang), math.cos(ang)])
    rows = []
    for t, w in ((0, 0.26), (0.24, 0.74), (0.58, 1.0), (0.84, 0.74), (1.0, 0.0)):
        c = np.array(root) + d * length * t + s * bend * t * t
        L, R = c + s * width * w, c - s * width * w
        h = thick * (1 - 0.6 * t) if t < 1 else 0.0      # the tip closes in one point
        rows.append((t, place(*L, depth), place(*c, depth + h), place(*R, depth), place(*c, depth - h * 0.6)))

    def uv(t, v):
        return kit.swatch_uv(sw, 0.25 + 0.6 * t + 0.2 * abs(v - 0.5)) if sw else (0.02 + 0.96 * t, kit.uv_v(row, v))
    for a, b in zip(rows[:-1], rows[1:]):
        for mid, o in ((2, normal), (4, -normal)):
            for side, v in ((1, 1.0), (3, 0.0)):
                # Split by hand: both sides must share the diagonal or slits appear.
                m.face([a[side], b[side], b[mid]], [uv(a[0], v), uv(b[0], v), uv(b[0], 0.5)], o)
                m.face([a[side], b[mid], a[mid]], [uv(a[0], v), uv(b[0], 0.5), uv(a[0], 0.5)], o)
    a, b = rows[0], rows[1]
    m.face([a[1], a[2], a[3], a[4]], [uv(0, 0.5)] * 4, np.mean(a[1:], 0) - np.mean(b[1:], 0))


def stroke(m, p, q, w, z, out=UP, w2=None):
    """Flat line, used by the glowing signs."""
    p, q = np.array([*p, z], float), np.array([*q, z], float)
    s = np.cross(UP, (q - p) / np.linalg.norm(q - p))
    w2 = w if w2 is None else w2
    m.face([p - s * w, q - s * w2, q + s * w2, p + s * w], [(0, 0)] * 4, out)


def extrude(m, poly, frame, y0, y1, sw, ks=None):
    """poly: (x, z) outline, counter clockwise seen from the front."""
    pts = [[np.array(frame @ Vector((x, y, z))) for x, z in poly] for y in (y0, y1)]
    c = np.mean(pts, (0, 1))
    n = len(poly)
    for i in range(n):
        j = (i + 1) % n
        f = [pts[0][i], pts[0][j], pts[1][j], pts[1][i]]
        e = np.array([poly[j][1] - poly[i][1], poly[i][0] - poly[j][0]])
        out = np.array(frame.to_3x3() @ Vector((e[0], 0, e[1])))
        m.face(f, flat(sw, 4, ks[i] if ks else 0.6), out)
    for k in (0, 1):
        m.face(pts[k], flat(sw, n, 0.3), np.mean(pts[k], 0) - c)


# --------------------------------------------------------------------------
TOP = 1.06
CIRCLE = np.array([0.0, -0.24])                  # where the net is laid
NEST = np.array([0.0, 0.36])


def track(m, c, size, z):
    """Bird footprint."""
    c = np.array(c)
    for a, ln in ((90, 1.0), (45, 0.86), (135, 0.86), (270, 0.70)):
        d = np.array([math.cos(math.radians(a)), math.sin(math.radians(a))])
        stroke(m, c - d * size * 0.04, c + d * size * ln, size * 0.12, z, w2=size * 0.045)


def build_base(m, runes):
    sq = 0.84
    lid(m, spin(m, [(1.52, 0.0), (1.52, 0.07)], 14, tone="stone", squash=sq)[-1], "stone")
    n = 14
    for i in range(n):
        h = 0.155 + rnd.uniform(-0.02, 0.025)
        a0, a1 = (i + 0.035) / n * TAU, (i + 0.965) / n * TAU
        r0, r1 = 1.00, 1.64 + rnd.uniform(-0.04, 0.05)

        def quad(inset, z):
            da = inset / 1.4
            return np.array([[r * math.cos(a), r * math.sin(a) * sq, z] for r, a in
                             ((r0, a0 + da), (r1 - inset, a0 + da), (r1 - inset, a1 - da), (r0, a1 - da))])
        lv = [quad(0, 0.0), quad(0, h - 0.045), quad(0.045, h)]
        c = lv[1].mean(0) - [0, 0, 0.05]
        for lo, hi, v in ((lv[0], lv[1], (0.05, 0.8)), (lv[1], lv[2], (0.86, 0.96))):
            for e in range(3):                    # the inner side is hidden
                p = [lo[e], lo[e + 1], hi[e + 1], hi[e]]
                out = np.mean(p, 0) - c
                m.face(p, [(0.17 * i + 0.2 * e, kit.uv_v("stone", v[0])), (0.17 * i + 0.2 * e + 0.2, kit.uv_v("stone", v[0])),
                           (0.17 * i + 0.2 * e + 0.2, kit.uv_v("stone", v[1])), (0.17 * i + 0.2 * e, kit.uv_v("stone", v[1]))], out)
        m.face(list(lv[2]), [(0.17 * i, kit.uv_v("stone", 0.25)), (0.17 * i + 0.25, kit.uv_v("stone", 0.25)),
                             (0.17 * i + 0.25, kit.uv_v("stone", 0.88)), (0.17 * i, kit.uv_v("stone", 0.88))], UP)
        # One sign per stone.
        am = (a0 + a1) / 2
        o, dr, da = np.array([1.37 * math.cos(am), 1.37 * math.sin(am) * sq]), np.array([math.cos(am), math.sin(am)]), np.array([-math.sin(am), math.cos(am)])
        P = lambda x, y: o + da * x + dr * y
        for a, b in [(((0, -.09), (0, .09)), ((0, .02), (.07, .09)), ((0, .02), (-.07, .09))),
                     (((-.06, -.08), (0, .09)), ((.06, -.08), (0, .09)), ((-.035, -.01), (.035, -.01))),
                     (((-.05, -.09), (-.05, .09)), ((-.05, .09), (.06, .02)), ((.06, .02), (-.05, -.03))),
                     (((0, -.09), (.065, 0)), ((.065, 0), (0, .09)), ((0, .09), (-.065, 0)), ((-.065, 0), (0, -.09)))][i % 4]:
            stroke(runes, P(*a), P(*b), 0.0135, h + 0.008)
    lid(m, spin(m, [(1.06, 0.0), (1.06, 0.25), (1.00, 0.30)], 14, tone="stone", squash=sq, turn=0.2)[-1], "stone")


def build_table(m, runes):
    # Trunk with roots below and branches above.
    spin(m, [(0.69, 0.27), (0.60, 0.34), (0.48, 0.44), (0.385, 0.57), (0.37, 0.70), (0.47, 0.82), (0.74, 0.93)], 20, tone="bark", squash=0.86,
         lobe=(5, [0.36, 0.30, 0.20, 0.10, 0.06, 0.14, 0.24]))
    ys = [-0.84, -0.62, -0.32, 0.0, 0.32, 0.62, 0.84]
    xs = [1.38 * (1 - abs(y) ** 2.6) ** (1 / 2.6) for y in ys]
    for j in range(6):
        g = 0.006
        m.strip([(-xs[j], ys[j] + g, TOP), (xs[j], ys[j] + g, TOP)], [(-xs[j + 1], ys[j + 1] - g, TOP), (xs[j + 1], ys[j + 1] - g, TOP)], "top", UP, 0.37 * j)
    ring = np.array([(x, y) for x, y in zip(xs, ys)] + [(-x, y) for x, y in zip(xs[::-1], ys[::-1])])
    t = np.roll(ring, -1, 0) - np.roll(ring, 1, 0)
    nr = np.stack([t[:, 1], -t[:, 0]], -1)
    nr /= np.linalg.norm(nr, axis=1, keepdims=True)
    k = len(ring)
    lid(m, np.c_[ring - nr * 0.02, np.full(k, TOP - 0.03)], "bark")       # seen through the gaps
    prof = [(-0.055, -0.002), (-0.045, 0.040), (0.055, 0.040), (0.085, 0.010), (0.085, -0.115), (0.040, -0.165), (-0.30, -0.165)]
    vs = [(0.4, 0.6), (0.25, 0.9), (0.85, 0.97), (0.04, 0.9), (0.1, 0.4), (0.1, 0.5)]
    rails = [np.c_[ring + nr * o, np.full(k, TOP + h)] for o, h in prof]
    for a in range(len(prof) - 1):
        do, dh = prof[a + 1][0] - prof[a][0], prof[a + 1][1] - prof[a][1]
        cl = lambda r: list(r) + [r[0]]
        m.strip(cl(rails[a]), cl(rails[a + 1]), "rim", lambda i, do=do, dh=dh: np.array([*((nr[i] + nr[(i + 1) % k]) / 2 * dh * (1 if a in (3, 4) or dh < 0 else 1)), 0]) * -1 + UP * do, 0.1 * a, vs[a])
    m.face(list(rails[-1]), [(p[0] * 0.3, kit.uv_v("bark", 0.5 + p[1] * 0.4)) for p in rails[-1]], DOWN)
    # Gold nails on the rim.
    for i in range(k):
        if i == k - 1:                            # the cloth hangs here
            continue
        p = (ring[i] + ring[(i + 1) % k]) / 2 + (nr[i] + nr[(i + 1) % k]) / 2 * 0.080
        o = np.array([*(nr[i] + nr[(i + 1) % k]), 0])
        o /= np.linalg.norm(o)
        s = np.cross(UP, o)
        c = np.array([*p, TOP - 0.052])
        q = [c + (s * x + UP * z) * 0.034 for x, z in ((1, 0), (0, 1), (-1, 0), (0, -1))]
        for e in range(4):
            m.face([q[e], q[(e + 1) % 4], c + o * 0.034], flat("gold", 3, 0.35 + 0.5 * (e < 2)), o + (q[e] - c) * 8)

    # Cloth over the front edge, with a footprint in gold.
    path = [(-0.70, TOP + 0.012), (-0.785, TOP + 0.050), (-0.905, TOP + 0.052), (-0.940, TOP + 0.012), (-0.945, TOP - 0.16), (-0.930, TOP - 0.36)]
    dp = np.gradient(np.array(path), axis=0)
    dp /= np.linalg.norm(dp, axis=1, keepdims=True)
    inner = np.array(path) - np.stack([dp[:, 1], -dp[:, 0]], -1) * 0.014     # towards the table
    for i in range(len(path) - 1):
        (y0, z0), (y1, z1), (b0, c0), (b1, c1) = path[i], path[i + 1], inner[i], inner[i + 1]
        o = np.array([0, z1 - z0, -(y1 - y0)])
        for x0, x1, sw in ((-0.25, 0.25, "cloth"), (-0.285, -0.25, "gold"), (0.25, 0.285, "gold")):
            m.face([(x0, y0, z0), (x1, y0, z0), (x1, y1, z1), (x0, y1, z1)], flat(sw, 2, 0.95 - 0.12 * i) + flat(sw, 2, 0.83 - 0.12 * i), o)
        m.face([(-0.285, b0, c0), (0.285, b0, c0), (0.285, b1, c1), (-0.285, b1, c1)], flat("cloth", 4, 0.2), -o)
        for g in (-1, 1):
            m.face([(g * 0.285, y0, z0), (g * 0.285, y1, z1), (g * 0.285, b1, c1), (g * 0.285, b0, c0)], flat("gold", 4, 0.4), np.array([g, 0, 0]))
    (y0, z0), (b0, c0) = path[0], inner[0]
    m.face([(-0.285, y0, z0), (0.285, y0, z0), (0.285, b0, c0), (-0.285, b0, c0)], flat("gold", 4, 0.4), np.array([0, 1.0, 0]))
    y, z = path[-1]
    tip = z - 0.17
    for g in (-1, 1):
        m.face([(g * 0.285, y, z), (0, y, tip), (0, y + 0.014, tip), (g * 0.285, y + 0.014, z)], flat("gold", 4, 0.3), np.array([g, 0, -1.0]))
    for off, o, kk in ((0, -1.0, 0.35), (0.014, 1.0, 0.2)):
        m.face([(-0.25, y + off, z), (0.25, y + off, z), (0, y + off, tip + 0.03)], flat("cloth", 3, kk), np.array([0, o, 0]))
        for g in (-1, 1):
            m.face([(g * 0.285, y + off, z), (g * 0.25, y + off, z), (0, y + off, tip + 0.03), (0, y + off, tip)], flat("gold", 4, kk + 0.3), np.array([0, o, 0]))
    for e_, (a, ln) in enumerate(((90, 0.105), (45, 0.09), (135, 0.09), (270, 0.06))):
        d, s = [np.array([math.cos(math.radians(a + e)), 0, math.sin(math.radians(a + e))]) for e in (0, 90)]
        c = np.array([0, -0.955 - 0.003 * e_, TOP - 0.235])      # never two faces in one plane
        m.face([c - d * 0.006 - s * 0.016, c + d * ln - s * 0.006, c + d * ln + s * 0.006, c - d * 0.006 + s * 0.016], flat("gold", 4, 0.9), np.array([0, -1.0, 0]))

    # Magic circle: this is where the net goes.
    z = TOP + 0.010
    for r0, r1 in ((0.400, 0.424), (0.300, 0.316)):
        a = np.linspace(0, TAU, 29)
        for p, q in zip(a[:-1], a[1:]):
            runes.face([[CIRCLE[0] + r * math.cos(e), CIRCLE[1] + r * math.sin(e), z] for r, e in ((r0, p), (r1, p), (r1, q), (r0, q))], [(0, 0)] * 4, UP)
    for i in range(8):
        a = (i + 0.5) / 8 * TAU
        d, s = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        c = CIRCLE + d * 0.358
        runes.face([[*(c + v), z] for v in (d * 0.03, s * 0.018, -d * 0.03, -s * 0.018)], [(0, 0)] * 4, UP)
    track(runes, CIRCLE - [0, 0.035], 0.20, z)


def build_wings(m):
    def wall(x):
        return 0.80 - 0.34 * (max(0.0, abs(x) - 0.15) / 1.4) ** 1.5       # wraps around the table
    bone = kit.curve([(0.15, 0.93), (0.24, 1.28), (0.43, 1.62), (0.72, 1.92), (1.02, 2.06)], 3)
    at = lambda t: bone[int(round(t * (len(bone) - 1)))]
    for g in (1, -1):
        place = lambda x, z, d, g=g: np.array([g * x, wall(x) - d, z])
        n = np.array([0, -1.0, 0])
        for i in range(8):
            t = i / 7
            feather(m, at(0.24 + 0.76 * t), math.radians(-14 + 88 * t), 0.80 + 0.36 * math.sin(math.pi * (0.12 + 0.70 * t)), 0.145, place, n,
                    "blue", depth=0.020 * (i % 2) + 0.012 * i, thick=0.034, bend=0.13)
        for i in range(6):
            t = i / 5
            feather(m, at(0.20 + 0.76 * t), math.radians(-8 + 80 * t), 0.50 + 0.07 * math.sin(math.pi * t), 0.115, place, n,
                    "purple", depth=0.125 + 0.020 * (i % 2) + 0.006 * i, thick=0.032, bend=0.07)
        tube(m, [place(x, z, 0.185) for x, z in bone], np.linspace(0.098, 0.052, len(bone)), 7, "gold")
        # Gem on the shoulder.
        x, z = at(0.42)
        c = place(x, z, 0.262)
        q = [c + np.array([a, 0, b]) * 0.075 for a, b in ((1, 0), (0, 1.35), (-1, 0), (0, -1.35))]
        for e in range(4):
            m.face([q[e], q[(e + 1) % 4], c + n * 0.055], flat("crystal", 3, 0.35 + 0.18 * e), n + (q[e] - c) * 4)
            m.face([q[e], q[(e + 1) % 4], c - n * 0.045], flat("crystal", 3, 0.25), (q[e] - c) * 4 - n)


def build_nest(m):
    at = (*NEST, 0)
    spin(m, [(0.215, TOP), (0.215, TOP + 0.03), (0.105, TOP + 0.08), (0.095, TOP + 0.12), (0.235, TOP + 0.20), (0.270, TOP + 0.235)], 12, at, sw="gold")
    a = np.arange(12) / 12 * TAU
    lid(m, np.stack([NEST[0] + 0.27 * np.cos(a), NEST[1] + 0.27 * np.sin(a), np.full(12, TOP + 0.24)], -1), sw="ink")
    for i, (r, z, tone) in enumerate(((0.255, 0.245, "bark"), (0.300, 0.265, "rim"), (0.262, 0.300, "top"), (0.318, 0.312, "bark"), (0.285, 0.350, "rim"))):
        ph = i * 1.9
        rr = r + 0.022 * np.sin(3 * a + ph)
        tube(m, np.stack([NEST[0] + rr * np.cos(a), NEST[1] + rr * np.sin(a), TOP + z + 0.020 * np.sin(2 * a + ph)], -1), 0.034, 4, tone, closed=True)
    for i in range(9):
        t = i / 9 * TAU + 0.3
        c = np.array([NEST[0] + 0.30 * math.cos(t), NEST[1] + 0.30 * math.sin(t), TOP + 0.31])
        d = np.array([-math.sin(t), math.cos(t), rnd.uniform(-0.25, 0.45)]) * 0.17 + np.array([math.cos(t), math.sin(t), 0]) * 0.05
        tube(m, [c - d, c + d], [0.017, 0.010], 3, ("top", "rim")[i % 2])


def build_props(m, flames):
    # Open spell book.
    fr = Matrix.Translation((-0.86, -0.30, TOP)) @ Matrix.Rotation(math.radians(24), 4, "Z")
    extrude(m, [(-0.275, 0.004), (0.275, 0.004), (0.275, 0.026), (-0.275, 0.026)], fr, -0.205, 0.205, "leather", [0.2, 0.7, 0.8, 0.5])
    for g in (1, -1):
        page = [(0.0, 0.026), (0.252, 0.026), (0.252, 0.046), (0.170, 0.082), (0.075, 0.090), (0.0, 0.055)]
        extrude(m, page if g > 0 else [(-x, z) for x, z in page[::-1]], fr, -0.185, 0.185, "paper",
                [0.3, 0.45, 0.80, 0.95, 0.75, 0.3] if g > 0 else [0.75, 0.95, 0.80, 0.45, 0.3, 0.3])
        for i, w in enumerate((0.085, 0.085, 0.055)):      # written lines
            y = 0.105 - 0.075 * i
            q = [np.array(fr @ Vector((g * x, yy, z))) for x, yy, z in ((0.080, y, 0.099), (0.080 + w, y, 0.0915), (0.080 + w, y - 0.026, 0.0915), (0.080, y - 0.026, 0.099))]
            m.face(q, flat("ink", 4, 0.8), UP)

    # Candles on a gold dish, and a lonely one at the other side.
    def candle(x, y, z, h, r):
        top = spin(m, [(r * 1.05, z), (r, z + h * 0.5), (r * 0.98, z + h - 0.03), (r * 1.13, z + h - 0.018), (r * 1.05, z + h)], 8, (x, y, 0), sw="wax")[-1]
        lid(m, top, sw="wax", k=0.95)
        spin(flames, [(0.006, z + h + 0.012), (r * 0.52, z + h + 0.050), (r * 0.44, z + h + 0.085), (0.001, z + h + 0.165)], 6, (x, y, 0), sw="wax")
    dish = spin(m, [(0.20, TOP), (0.265, TOP + 0.028), (0.255, TOP + 0.036)], 12, (0.95, -0.10, 0), sw="gold")[-1]
    lid(m, dish, sw="gold", k=0.45)
    for c in ((0.99, 0.02, 0.34, 0.066), (1.06, -0.18, 0.22, 0.060), (0.85, -0.16, 0.14, 0.064)):
        candle(c[0], c[1], TOP + 0.03, c[2], c[3])
    lid(m, spin(m, [(0.105, TOP), (0.125, TOP + 0.022), (0.118, TOP + 0.028)], 10, (-1.03, 0.16, 0), sw="gold")[-1], sw="gold", k=0.45)
    candle(-1.03, 0.16, TOP + 0.02, 0.26, 0.062)

    # Ink pot with a quill, and loose feathers: the price of an enchantment.
    x, y = 0.66, -0.55
    lid(m, spin(m, [(0.070, TOP), (0.085, TOP + 0.03), (0.080, TOP + 0.075), (0.042, TOP + 0.10), (0.052, TOP + 0.125)], 8, (x, y, 0), sw="ink")[-1], sw="ink", k=0.1)
    ex, ez = np.array([0.52, 0.10, 0.85]), np.array([-0.80, -0.30, 0.52])
    ex, en = ex / np.linalg.norm(ex), np.cross(ex, ez)
    en /= np.linalg.norm(en)
    ez = np.cross(en, ex)
    if en[1] > 0:
        en, ez = -en, ez
    o = np.array([x, y, TOP + 0.075])
    feather(m, (0, 0), 0, 0.58, 0.070, lambda a, b, d: o + ex * a + ez * b + en * d, en, sw="paper", thick=0.014, bend=0.07)
    for fx, fy, ang, row in ((-0.66, -0.66, 12, "purple"), (0.40, 0.22, -38, "blue"), (-0.46, 0.14, 152, "blue")):
        feather(m, (fx, fy), math.radians(ang), 0.30, 0.046, lambda a, b, d: np.array([a, b, TOP + 0.014 + d]), UP, row, thick=0.018, bend=0.03)

    # Crystals growing between the stones.
    for x, y, h, r, tx, ty in ((-1.36, -0.60, 0.50, 0.085, -14, 12), (-1.50, -0.42, 0.32, 0.066, -26, 2), (-1.18, -0.78, 0.27, 0.060, -4, 26),
                               (1.42, -0.52, 0.42, 0.078, 18, 10), (1.27, -0.70, 0.27, 0.060, 6, 26), (1.38, 0.62, 0.46, 0.080, 16, -14), (-1.30, 0.70, 0.36, 0.070, -14, -18)):
        rot = (Matrix.Rotation(math.radians(tx), 3, "Y") @ Matrix.Rotation(math.radians(ty), 3, "X"))
        spin(m, [(r * 0.8, 0), (r, h * 0.62), (0.0005, h)], 6, (x, y, 0.09), sw="crystal", tilt=rot)


def build_egg(mat, parent):
    m = kit.Mesh()
    n, zs = 8, [-0.285, -0.235, -0.12, 0.03, 0.17, 0.262, 0.300]
    rings = []
    for q, z in enumerate(zs):
        t = z / 0.3
        r = 0.205 * math.sqrt(max(0.0, 1 - t * t)) * (1 - 0.16 * t)
        a = (np.arange(n) + 0.5 * (q % 2)) / n * TAU
        rings.append(np.stack([r * np.cos(a), r * np.sin(a), np.full(n, z)], -1) if 0 < q < len(zs) - 1 else np.array([[0, 0, z]]))
    k = lambda c: 0.50 + 1.45 * c[2] + rnd.uniform(-0.13, 0.13)

    def tri(*p):
        c = np.mean(p, 0)
        m.face(p, flat("egg", 3, min(0.97, max(0.03, k(c)))), c)
    for i in range(n):
        j = (i + 1) % n
        tri(rings[0][0], rings[1][i], rings[1][j])
        tri(rings[-1][0], rings[-2][i], rings[-2][j])
        for q in range(1, len(zs) - 2):
            lo, hi = rings[q], rings[q + 1]
            if q % 2:                              # lower ring is the shifted one
                tri(lo[i], lo[j], hi[j])
                tri(hi[i], hi[j], lo[i])
            else:
                tri(lo[i], lo[j], hi[i])
                tri(hi[i], hi[j], lo[j])
    for i in range(5):
        a = i / 5 * TAU + 0.4
        c, h = np.array([0.40 * math.cos(a), 0.40 * math.sin(a), 0.10 * math.sin(i * 2.4)]), 0.075 + 0.02 * (i % 2)
        q = [c + np.array([math.cos(e), math.sin(e), 0]) * 0.036 for e in (0, TAU / 4, TAU / 2, TAU * 3 / 4)]
        for e in range(4):
            for s in (1, -1):
                p = [q[e], q[(e + 1) % 4], c + UP * h * s]
                m.face(p, flat("egg", 3, 0.35 + 0.3 * (s > 0) + 0.25 * (e % 2)), np.mean(p, 0) - c)
    ob = m.build("Egg", mat, parent, sharp=1)
    ob.location = (*NEST, TOP + 0.80)
    return ob


def build(out):
    im = atlas(out)

    def material(name, rough, glow=0.0, colour=None):
        n = base.Nodes(name)
        lin = [c ** 2.2 for c in colour] + [1] if colour else n.new("TexImage", {"image": im}).outputs[0]
        p = n.new("BsdfPrincipled", Base_Color=lin, Roughness=rough, Metallic=0.0)
        if glow:
            n.set(p, "Emission Color", lin)
            n.set(p, "Emission Strength", glow)
        return n.finish(p.outputs[0])
    root = bpy.data.objects.new("EnchantTable", None)
    bpy.context.scene.collection.objects.link(root)
    table, runes, flames = kit.Mesh(), kit.Mesh(), kit.Mesh()
    build_base(table, runes)
    build_table(table, runes)
    build_wings(table)
    build_nest(table)
    build_props(table, flames)
    return [table.build("Table", material("Enchant_Paint", 0.60), root, 34), build_egg(material("Enchant_Egg", 0.15, 0.55), root),
            runes.build("Runes", material("Enchant_Runes", 0.5, 3.0, RUNE), root), flames.build("Flames", material("Enchant_Flames", 0.5, 5.0, FLAME), root)]


CAMERAS = {
    "front": ((-2.7, -7.6, 3.9), (0.0, 0.05, 1.36), 56),
    "close": ((0.9, -3.9, 3.0), (0.0, -0.05, 1.28), 46),
    "back": ((-2.7, -7.6, 3.9), (0.0, 0.05, 1.36), 56),      # the table is turned round
}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--render", nargs="*", default=[], choices=list(CAMERAS))
    ap.add_argument("--samples", type=int, default=24)
    ap.add_argument("--scale", type=int, default=100)
    args = ap.parse_args(argv)
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    base.setup_render(args.samples)
    obs = build(out)
    total = 0
    for o in obs:
        o.data.calc_loop_triangles()
        total += len(o.data.loop_triangles)
        print(f"  {o.name}: {len(o.data.loop_triangles)} triangles")
    print("  total:", total)
    # Export in studs with the size baked in, then go back to the studio size.
    for f in (STUDS, 1 / STUDS):
        for o in obs:
            o.data.transform(Matrix.Scale(f, 4))
            o.location *= f
        if f > 1:
            bpy.context.view_layer.update()
            bpy.ops.export_scene.gltf(filepath=os.path.join(out, "enchant_table.glb"), export_format="GLB")

    base.build_studio()
    sc = bpy.context.scene
    bpy.data.objects["Backdrop"].location.z = 2.15
    for name, loc, power in (("Key", (-3.4, -4.2, 5.6), 330), ("Fill", (4.6, -4.4, 2.6), 60), ("Rim", (1.6, 2.6, 5.0), 260), ("Rim low", (-4.4, 2.6, 3.4), 180)):
        o = bpy.data.objects[name]
        o.location, o.data.energy, o.visible_camera, o.visible_glossy = loc, power, False, False
        o.rotation_euler = (Vector((0, 0, 1.1)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    for name, loc, power, col in (("Egg light", (0, 0.05, TOP + 0.62), 9, (0.62, 0.55, 1.0)), ("Candle light", (0.96, -0.12, TOP + 0.62), 5, (1.0, 0.62, 0.28))):
        d = bpy.data.lights.new(name, "POINT")
        d.energy, d.color, d.shadow_soft_size = power, col, 0.12
        o = bpy.data.objects.new(name, d)
        o.location, o.parent = loc, obs[0].parent
        sc.collection.objects.link(o)
    for name, (loc, target, lens) in CAMERAS.items():
        cam = bpy.data.objects.new(f"Camera {name}", bpy.data.cameras.new(name))
        cam.data.lens, cam.location = lens, loc
        cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        sc.collection.objects.link(cam)
    sc.camera = bpy.data.objects["Camera front"]
    sc.render.resolution_x, sc.render.resolution_y = 1200, 1000
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "enchant_table.blend"), compress=True)
    for name in args.render:
        sc.camera = bpy.data.objects[f"Camera {name}"]
        obs[0].parent.rotation_euler.z = math.radians(200) if name == "back" else 0
        sc.render.resolution_percentage = args.scale
        sc.render.filepath = os.path.join(out, f"table_{name}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
