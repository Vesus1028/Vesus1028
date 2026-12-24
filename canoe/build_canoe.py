"""
Low poly wooden canoe, generated from code in Blender.

    pip install bpy
    python build_canoe.py --out out                       # .glb + .blend
    python build_canoe.py --out out --render side top

Bow towards +X, +Z up, about 4.4 units long. Three meshes (Canoe, Paddle, Rope)
share one 512 px painted wood texture.
"""
import argparse
import math
import os
import sys

import bpy
import bmesh  # only available once bpy is loaded
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ice_net"))
import build_ice_net as base

# --------------------------------------------------------------------------
# Painted wood atlas: one plank per row, tiling along U. Colours are sRGB.
# --------------------------------------------------------------------------
TONES = {
    "hull_a": (0.54, 0.325, 0.175), "hull_b": (0.47, 0.275, 0.145), "hull_c": (0.60, 0.375, 0.21),
    "inside": (0.42, 0.25, 0.14), "rim": (0.66, 0.42, 0.225), "seat": (0.70, 0.52, 0.34),
    "dark": (0.235, 0.13, 0.075), "misc": None,
}
MISC = {"rope": (0.80, 0.66, 0.43), "iron": (0.27, 0.29, 0.33), "red": (0.72, 0.17, 0.13), "gap": (0.12, 0.065, 0.04)}
ROWS, SWATCH = list(TONES), list(MISC)
TEX, ROW_H = 512, 64
U_PER_UNIT = 0.45


def wood_texture(folder):
    rng = np.random.default_rng(11)
    fx, fy = np.meshgrid(np.fft.fftfreq(TEX) * TEX, np.fft.fftfreq(TEX) * TEX)

    def streaks(stretch, lo, hi):
        f = np.hypot(fx * stretch, fy)
        amp = np.where((f > lo) & (f < hi), 1 / np.maximum(f, 1), 0)
        n = np.fft.ifft2(amp * np.exp(1j * rng.uniform(0, base.TAU, (TEX, TEX)))).real
        return n / n.std()

    grain, fine = streaks(16, 6, 90), streaks(30, 40, 250)
    lines = np.clip(1 - np.abs(streaks(14, 8, 60)) * 5.5, 0, 1)
    px = np.ones((TEX, TEX, 4), np.float32)
    y = (np.arange(ROW_H) + 0.5) / ROW_H
    # Light worn upper edge, shaded lower edge.
    edge = 0.90 + 0.12 * y + 0.24 * np.clip((y - 0.90) / 0.08, 0, 1) - 0.32 * np.clip((0.12 - y) / 0.10, 0, 1)
    for i, name in enumerate(ROWS):
        r = slice(i * ROW_H, (i + 1) * ROW_H)
        if name == "misc":
            for k, sw in enumerate(SWATCH):
                w = TEX // len(SWATCH)
                px[r, k * w:(k + 1) * w, :3] = np.array(MISC[sw]) * (0.72 + 0.40 * y)[:, None, None]
            continue
        k = (1 + 0.075 * grain[r] + 0.030 * fine[r] - 0.20 * lines[r]) * edge[:, None]
        px[r, :, :3] = np.array(TONES[name]) * k[..., None]
    px[..., :3] = np.clip(px[..., :3], 0, 1)
    im = bpy.data.images.new("Canoe_Wood", TEX, TEX)
    im.pixels.foreach_set(px.ravel())
    im.filepath_raw, im.file_format = os.path.join(folder, "canoe_wood.png"), "PNG"
    im.save()
    im.pack()
    return im


def uv_v(tone, k):
    return (ROWS.index(tone) + 0.04 + 0.92 * k) / len(ROWS)


def swatch_uv(name, k=0.6):
    return (SWATCH.index(name) + 0.5) / len(SWATCH), uv_v("misc", k)


class Mesh:
    """Faces are given with the direction they must look at, so that culling
    of back faces in the game never opens holes."""

    def __init__(self):
        self.v, self.f, self.uv = [], [], []

    def face(self, pts, uvs, out):
        pts = [np.asarray(p, float) for p in pts]
        keep = [i for i in range(len(pts)) if np.linalg.norm(pts[i] - pts[i - 1]) > 1e-5]
        if len(keep) < 3:
            return
        pts, uvs = [pts[i] for i in keep], [uvs[i] for i in keep]
        n = sum(np.cross(pts[i] - pts[0], pts[i + 1] - pts[0]) for i in range(1, len(pts) - 1))
        if np.dot(n, out) < 0:
            pts, uvs = pts[::-1], uvs[::-1]
        self.f.append(list(range(len(self.v), len(self.v) + len(pts))))
        self.v += pts
        self.uv += uvs

    def strip(self, lower, upper, tone, out, u0=0.0, v=(0, 1)):
        """Plank between two edges that run lengthwise."""
        u = u0
        for i in range(len(lower) - 1):
            du = np.linalg.norm(np.subtract(lower[i + 1], lower[i])) * U_PER_UNIT
            o = out(i) if callable(out) else out
            self.face([lower[i], lower[i + 1], upper[i + 1], upper[i]],
                      [(u, uv_v(tone, v[0])), (u + du, uv_v(tone, v[0])), (u + du, uv_v(tone, v[1])), (u, uv_v(tone, v[1]))], o)
            u += du

    def board(self, a0, a1, b0, b1, thick, tone, u0=0.0, bottom=True):
        """Flat plank. a0-a1 is one long edge, b0-b1 the other, both on top."""
        a0, a1, b0, b1 = (np.asarray(p, float) for p in (a0, a1, b0, b1))
        d = np.array([0, 0, -thick])
        mid = (a0 + a1 + b0 + b1) / 4
        self.strip([a0, a1], [b0, b1], tone, np.array([0, 0, 1.0]), u0)
        for p, q in ((a0, a1), (b0, b1), (a0, b0), (a1, b1)):
            o = (p + q) / 2 - mid
            self.strip([p + d, q + d], [p, q], tone, o, u0, (0.25, 0.75))
        if bottom:
            self.strip([a0 + d, a1 + d], [b0 + d, b1 + d], tone, np.array([0, 0, -1.0]), u0)

    def build(self, name, mat, parent, sharp=32):
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(p) for p in self.v], [], self.f)
        me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.array(self.uv, np.float32).ravel())
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-4)
        bm.to_mesh(me)
        bm.free()
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(sharp))
        me.materials.append(mat)
        ob = bpy.data.objects.new(name, me)
        ob.parent = parent
        bpy.context.scene.collection.objects.link(ob)
        return ob


# --------------------------------------------------------------------------
# Hull shape. s: 0 stern .. 1 bow, t: 0 bottom .. 1 gunwale
# --------------------------------------------------------------------------
WALL = 0.05
STRAKES = [0.0, 0.26, 0.51, 0.76, 1.0]
RIBS = [0.13, 0.30, 0.47, 0.64, 0.79]


def beam(s):
    if s < 0.42:
        return 0.50 + 0.18 * math.sin(math.pi / 2 * s / 0.42)
    return 0.032 + 0.648 * math.cos(math.pi / 2 * ((s - 0.42) / 0.58) ** 1.65)


def sheer(s):
    return 0.60 + 0.36 * max(0, (s - 0.35) / 0.65) ** 2.1 + 0.13 * max(0, (0.35 - s) / 0.35) ** 2


def keel(s):
    return 0.17 * max(0, (s - 0.45) / 0.55) ** 2.4 + 0.07 * max(0, (0.35 - s) / 0.35) ** 2


def section(s, t):
    b = beam(s)
    bb = 0.032 + (b - 0.032) * 0.62 * (1 - 0.22 * s)
    y = bb + (b - bb) * t ** 0.72
    z = keel(s) + (sheer(s) - keel(s)) * t ** 1.12
    x = (-1.86 + 3.54 * s) * (1 - t ** 0.8) + (-2.12 + 4.30 * s) * t ** 0.8
    return np.array([x, y, z])


def hull(s, t, off=0.0, side=1):
    p = section(s, t)
    a, b = section(s, max(0.0, t - 0.04) + 1e-4), section(s, min(1.0, t + 0.04))
    n = np.array([0, b[2] - a[2], -(b[1] - a[1])])
    p = p + n / np.linalg.norm(n) * off
    p[1] = max(p[1], 0.0) * side
    return p


def inner_half_width(x, z):
    """Free half width inside the hull at a given place."""
    lo, hi = 0.0, 1.0
    for _ in range(40):
        s = (lo + hi) / 2
        t = min(1, max(0, (z - keel(s)) / (sheer(s) - keel(s)))) ** (1 / 1.12)
        lo, hi = (s, hi) if section(s, t)[0] < x else (lo, s)
    return max(0.0, hull(s, t, -WALL)[1])


def build_canoe(mat, parent):
    m = Mesh()
    up, down = np.array([0, 0, 1.0]), np.array([0, 0, -1.0])
    ss = [1 - (1 - i / 15) ** 1.2 for i in range(16)]
    outer = ["hull_b", "hull_a", "hull_c", "hull_a"]
    joints = [6, 9, 5, 10]                       # where each strake changes plank

    for sd in (1, -1):
        away = np.array([0.0, sd, 0.0])
        for k in range(4):
            t0, t1 = STRAKES[k], STRAKES[k + 1]
            lap = [hull(s, t0, 0.032, sd) for s in ss]
            under = [hull(s, t0, 0.0, sd) for s in ss]
            top = [hull(s, t1, 0.0, sd) for s in ss]
            j = joints[k] + (2 if sd < 0 else 0)
            other = ["hull_a", "hull_c", "hull_b", "hull_b"][k]
            m.strip(lap[:j + 1], top[:j + 1], outer[k], away, 0.13 * k + 0.3 * sd)
            m.strip(lap[j:], top[j:], other, away, 0.41 * k + 0.17 * sd)
            if k:
                m.strip(under, lap, "dark", down, 0, (0.3, 0.6))
            m.strip([hull(s, t0, -WALL, sd) for s in ss], [hull(s, t1, -WALL, sd) for s in ss],
                    "inside", -away, 0.23 * k + 0.5 * sd)
        # Gunwale: chamfered bar on top of the planking.
        edge = [hull(s, 1.0, 0, sd) for s in ss]
        edge[0] = edge[0] + (edge[0] - edge[1]) * 0.35
        tang = np.gradient(np.array(edge), axis=0)
        nrm = np.stack([-tang[:, 1], tang[:, 0], 0 * tang[:, 0]], -1) * sd
        nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
        prof = [(-0.078, -0.045), (-0.078, 0.030), (-0.058, 0.050), (0.040, 0.050), (0.064, 0.026), (0.064, -0.050), (-0.078, -0.045)]
        rails = []
        for o, h in prof:
            rail = [e + n * o + up * h for e, n in zip(edge, nrm)]
            for q in rail:                       # both sides meet at the bow
                q[1] = sd * max(0.0, q[1] * sd)
            rails.append(rail)
        for a, (r0, r1) in enumerate(zip(rails[:-1], rails[1:])):
            do, dh = prof[a + 1][0] - prof[a][0], prof[a + 1][1] - prof[a][1]
            m.strip(r0, r1, "rim", lambda i, do=do, dh=dh: nrm[i] * -dh + up * do, 0.2 * a, (0, 0.96) if a == 2 else (0.30, 0.70))
        cap = [r[0] for r in rails]
        m.face(cap, [(0.02 * i, uv_v("rim", 0.5)) for i in range(len(cap))], np.array([-1.0, 0, 0]))
        cap = [r[-1] for r in rails]
        m.face(cap, [(0.02 * i, uv_v("rim", 0.5)) for i in range(len(cap))], np.array([1.0, 0, 0]))

        # Ribs, seat riser and rivets.
        for rs in RIBS:
            ts = [0.10, 0.36, 0.66, 0.96]
            wd = np.array([0.034, 0, 0])
            wall = [hull(rs, t, -WALL + 0.004, sd) for t in ts]
            face = [hull(rs, t, -WALL - 0.045, sd) for t in ts]
            m.strip([p - wd for p in face], [p + wd for p in face], "hull_c", -away, rs)
            for g in (-1, 1):
                m.strip([p + wd * g for p in wall], [p + wd * g for p in face], "hull_c", np.array([g, 0, 0.0]), rs, (0.2, 0.6))
            m.face([wall[-1] - wd, wall[-1] + wd, face[-1] + wd, face[-1] - wd], [(0.02 * q, uv_v("hull_c", 0.6)) for q in range(4)], up)
            for k in range(4):
                c = hull(rs, STRAKES[k] + 0.055, 0.016, sd)
                r = 0.016
                ring = [c + np.array([r, 0, 0]), c + np.array([0, 0, r]), c - np.array([r, 0, 0]), c - np.array([0, 0, r])]
                tip = c + away * 0.022
                for i in range(4):
                    m.face([ring[i], ring[(i + 1) % 4], tip], [swatch_uv("iron", 0.4 + 0.3 * (i < 2))] * 3, away + (ring[i] - c) * 5)

    # Bottom planking.
    lo = [hull(s, 0, 0.032, 1) for s in ss], [hull(s, 0, 0.032, -1) for s in ss]
    m.strip(lo[0], lo[1], "dark", down)

    # Floor boards over a dark gap.
    floor = []
    for s in [-0.03] + [0.89 * i / 9 for i in range(10)] + [0.95, 0.995]:
        x, z = section(s, 0)[0], keel(max(0, s)) + 0.075
        floor.append((x, z, inner_half_width(x, z)))
    m.strip([(x, -w - 0.03, z - 0.016) for x, z, w in floor], [(x, w + 0.03, z - 0.016) for x, z, w in floor], "dark", up, 0, (0.15, 0.25))
    floor = floor[1:-2]
    for j in range(5):
        a, b = -1 + 0.4 * j + 0.022, -1 + 0.4 * (j + 1) - 0.022
        m.strip([(x, w * a, z) for x, z, w in floor], [(x, w * b, z) for x, z, w in floor],
                ["hull_a", "hull_c", "hull_a", "hull_b", "hull_c"][j], up, 0.31 * j)

    # Transom: same strakes, closed by a gently arched beam.
    for k in range(4):
        a, b = hull(0, STRAKES[k], 0.032), hull(0, STRAKES[k + 1], 0.0)
        ax, bx = np.array([-0.085, 0, 0]), np.array([-0.055, 0, 0])
        mir = np.array([1, -1, 1.0])
        tone = ["hull_b", "hull_c", "hull_a", "hull_c"][k]
        m.strip([a * mir + ax, a + ax], [b * mir + bx, b + bx], tone, np.array([-1.0, 0, 0]), 0.37 * k)
        c = hull(0, STRAKES[k], 0.0) + bx
        m.strip([c * mir, c], [a * mir + ax, a + ax], "dark", down, 0, (0.3, 0.6))
        for f in (mir, np.ones(3)):              # corners between planking and transom
            m.face([a * f, (a + ax) * f, c * f, hull(0, STRAKES[k], 0.0) * f], [(0.02 * q, uv_v("dark", 0.5)) for q in range(4)], down)
        if k == 0:
            m.strip([a * mir, a], [c * mir, c], "dark", down, 0, (0.3, 0.6))
        for g in (1, -1):
            f = np.array([1, g, 1.0])
            m.strip([a * f + ax, a * f], [b * f + bx, b * f], tone, np.array([0, g, 0.0]), 0.2, (0.2, 0.8))
        i0, i1 = hull(0, STRAKES[k], -WALL) + [0.03, 0, 0], hull(0, STRAKES[k + 1], -WALL) + [0.03, 0, 0]
        m.strip([i0 * mir, i0], [i1 * mir, i1], "inside", np.array([1.0, 0, 0]), 0.2 * k)
    e = hull(0, 1.0)
    ys = np.linspace(-e[1] - 0.005, e[1] + 0.005, 9)
    arch = [0.052 + 0.075 * math.cos(math.pi / 2 * abs(y) / ys[-1]) ** 0.8 for y in ys]
    x0, x1 = e[0] - 0.125, e[0] + 0.055
    fl = [(x0, y, e[2] - 0.06) for y in ys], [(x0, y, e[2] + h) for y, h in zip(ys, arch)]
    bk = [(x1, y, e[2] - 0.06) for y in ys], [(x1, y, e[2] + h) for y, h in zip(ys, arch)]
    m.strip(*fl, "rim", np.array([-1.0, 0, 0]))
    m.strip(*bk, "rim", np.array([1.0, 0, 0]))
    m.strip(fl[1], bk[1], "rim", up, 0.3)
    m.strip(fl[0], bk[0], "rim", down, 0.3)
    for i, g in ((0, -1), (-1, 1)):
        m.strip([fl[0][i], bk[0][i]], [fl[1][i], bk[1][i]], "rim", np.array([0, g, 0.0]), 0, (0.2, 0.8))

    # Stem and keel: one bar that runs down the bow and along the bottom.
    path = [hull(1.0, t)[[0, 2]] for t in (1.0, 0.85, 0.68, 0.5, 0.32, 0.15)] + [section(s, 0)[[0, 2]] for s in (0.97, 0.9, 0.8, 0.66, 0.45, 0.22, 0.0)]
    path = np.array([path[0] + [0.075, 0.20], path[0] + [0.035, 0.09]] + path)
    tg = np.gradient(path, axis=0)
    tg /= np.linalg.norm(tg, axis=1, keepdims=True)
    out = np.stack([-tg[:, 1], tg[:, 0]], -1)
    half = np.interp(np.arange(len(path)), [0, 2, 8, len(path) - 1], [0.062, 0.070, 0.055, 0.045])
    front = np.interp(np.arange(len(path)), [0, 2, 8, len(path) - 1], [0.050, 0.085, 0.085, 0.075])
    back = np.interp(np.arange(len(path)), [0, 2, 8, len(path) - 1], [0.055, 0.075, 0.02, 0.0])

    def rail(depth, g, w=1.0):
        return [np.array([p[0] + o[0] * d, g * h * w, p[1] + o[1] * d]) for p, o, d, h in zip(path, out, depth, half)]
    F, B = [rail(front, g, 0.62) for g in (1, -1)], [rail(-back, g) for g in (1, -1)]
    M = [rail(front * 0.62, g) for g in (1, -1)]
    o3 = lambda i: np.array([out[i][0], 0, out[i][1]])
    m.strip(F[0], F[1], "rim", o3)
    m.strip(B[0], B[1], "rim", lambda i: -o3(i))
    for q, g in ((0, 1), (1, -1)):
        m.strip(B[q], M[q], "rim", np.array([0, g, 0.0]), 0.1, (0.15, 0.85))
        m.strip(M[q], F[q], "rim", lambda i, g=g: o3(i) + np.array([0, g, 0]), 0.1, (0.4, 0.7))
    for i, d in ((0, up), (-1, np.array([-1.0, 0, 0]))):
        m.face([B[0][i], M[0][i], F[0][i], F[1][i], M[1][i], B[1][i]], [(0.02 * q, uv_v("rim", 0.8)) for q in range(6)], d)

    # Benches: two boards each, resting on a riser that follows the hull.
    for c, z, w in ((-1.62, 0.455, 0.40), (-0.42, 0.40, 0.32), (0.72, 0.44, 0.30)):
        for g, tone in ((-1, "seat"), (1, "seat")):
            xa, xb = sorted((c + g * 0.007, c + g * w / 2))
            ya, yb = inner_half_width(xa, z) + 0.006, inner_half_width(xb, z) + 0.006
            m.board((xa, -ya, z), (xa, ya, z), (xb, -yb, z), (xb, yb, z), 0.052, tone, 0.37 * g + c)
        for sd in (1, -1):
            xs = np.linspace(c - w * 0.62, c + w * 0.62, 3)
            ys = [inner_half_width(x, z - 0.09) for x in xs]
            a = [np.array([x, sd * (y + 0.01), z - 0.052]) for x, y in zip(xs, ys)]
            b = [p - [0, sd * 0.055, 0] for p in a]
            dn = np.array([0, 0, -0.075])
            inw = np.array([0, -sd, 0.0])
            m.strip(b, a, "hull_c", up, 0, (0.3, 0.6))
            m.strip([p + dn for p in b], b, "hull_c", inw, 0, (0.1, 0.9))
            m.strip([p + dn for p in b], [p + dn for p in a], "hull_c", down, 0, (0.3, 0.6))
            for i, g in ((0, -1.0), (-1, 1.0)):
                m.face([a[i], b[i], b[i] + dn, a[i] + dn], [(0.02 * q, uv_v("hull_c", 0.5)) for q in range(4)], np.array([g, 0, 0]))

    # Small fore deck, two boards wide.
    ds = [0.80, 0.86, 0.92, 0.97, 1.0]
    dk = [hull(s, 1.0) for s in ds]
    for sd in (1, -1):
        m.strip([(p[0], 0.004 * sd, p[2] + 0.018) for p in dk], [(p[0], sd * max(0.004, p[1] - 0.03), p[2] + 0.018) for p in dk],
                "seat", up, 0.4 * sd)
    p = dk[0]
    m.strip([(p[0], -p[1] + 0.03, p[2] - 0.05), (p[0], p[1] - 0.03, p[2] - 0.05)], [(p[0], -p[1] + 0.03, p[2] + 0.018), (p[0], p[1] - 0.03, p[2] + 0.018)],
            "seat", np.array([-1.0, 0, 0]), 0, (0.2, 0.8))
    return m.build("Canoe", mat, parent)


def tube(name, items, mat, parent):
    """items: (path, radius, sides, closed, swatch or wood tone)."""
    obs = []
    for path, radius, sides, closed, tone in items:
        mb = base.MeshBuilder()
        base.sweep(mb, path, radius, sides, closed=closed)
        ob = mb.build(name, mat, sharp=40)
        me = ob.data
        if tone in MISC:
            uv = [c for l in me.loops for c in swatch_uv(tone, 0.45 + 0.45 * me.vertices[l.vertex_index].normal.z)]
        else:
            uv = [c for l in me.loops for c in (me.vertices[l.vertex_index].co.x * U_PER_UNIT, uv_v(tone, 0.5 + 0.35 * me.vertices[l.vertex_index].normal.z))]
        me.uv_layers[0].data.foreach_set("uv", uv)
        obs.append(ob)
    if len(obs) > 1:
        with bpy.context.temp_override(active_object=obs[0], selected_editable_objects=obs):
            bpy.ops.object.join()
    obs[0].name = obs[0].data.name = name
    obs[0].parent = parent
    return obs[0]


def curve(points, per=4):
    """Smooth line through the points (Catmull-Rom)."""
    p = np.array([points[0], *points, points[-1]], float)
    t = (np.arange(per) / per)[:, None]
    out = []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
        out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
    return np.concatenate(out + [p[-1:]])


def build_rope(mat, parent):
    # Coil on the fore deck; the line runs over the gunwale to a ring on the stem.
    c = np.array([1.60, 0.0, sheer(0.86) + 0.042])
    a = np.linspace(0, 2.75 * base.TAU, 38)
    r = np.linspace(0.060, 0.135, 38)
    coil = np.stack([c[0] + r * np.cos(a), r * np.sin(a), c[2] + 0.207 * r * np.cos(a) + 0.010 * np.sin(a * 0.5) ** 2], -1)
    top = hull(1.0, 1.0)
    ring_c = np.array([hull(1.0, 0.72)[0] + 0.095, 0, hull(1.0, 0.72)[2] - 0.05])
    ang = np.arange(10) / 10 * base.TAU
    ring = ring_c + np.stack([0.03 - 0.018 * np.sin(ang), 0.055 * np.cos(ang), 0.055 * np.sin(ang) - 0.03], -1)
    line = curve([coil[-1], (1.76, -0.140, c[2] + 0.034), (1.92, -0.150, top[2] + 0.030), (2.05, -0.150, top[2] + 0.068),
                  (2.17, -0.140, top[2] + 0.010), (2.20, -0.110, top[2] - 0.13), ring_c + [0.055, -0.045, -0.02],
                  ring_c + [0.070, 0.010, -0.075], ring_c + [0.045, 0.025, -0.17], ring_c + [0.060, 0.010, -0.29]], 3)
    path = np.concatenate([coil[:-1], line])
    return tube("Rope", [(path, 0.021, 5, False, "rope"), (ring, 0.013, 5, True, "iron")], mat, parent)


def build_paddle(mat, parent):
    """Built along X, then laid on the benches."""
    L = 1.95
    shaft = np.array([[x, 0, 0] for x in (0.0, L * 0.35, L * 0.72)])
    grip = np.array([[-0.01, y, 0] for y in (-0.095, -0.05, 0.05, 0.095)])
    ob = tube("Paddle", [(shaft, 0.027, 8, False, "rim"), (grip, np.array([0.022, 0.032, 0.032, 0.022]), 7, False, "hull_b"),
                         (np.array([[L * 0.665, 0, 0], [L * 0.70, 0, 0]]), 0.034, 8, False, "red")], mat, None)
    m = Mesh()
    st = [(L * 0.70, 0.030, 0.026), (L * 0.77, 0.075, 0.022), (L * 0.86, 0.122, 0.017), (L * 0.95, 0.128, 0.013), (L * 0.99, 0.098, 0.010), (L * 1.005, 0.045, 0.007)]
    for g in (1, -1):
        o = np.array([0, 0, float(g)])
        for sd in (1, -1):
            m.strip([(x, 0, g * h) for x, w, h in st], [(x, sd * w, g * 0.005) for x, w, h in st], "rim", o, 0.2, (0.45, 0.93))
    for sd in (1, -1):
        m.strip([(x, sd * w, -0.005) for x, w, h in st], [(x, sd * w, 0.005) for x, w, h in st], "rim", np.array([0, sd, 0.0]), 0, (0.9, 0.95))
    x, w, h = st[-1]
    m.face([(x, -w, -.005), (x, 0, -h), (x, w, -.005), (x, w, .005), (x, 0, h), (x, -w, .005)], [(0, uv_v("rim", .9))] * 6, np.array([1.0, 0, 0]))
    blade = m.build("Blade", mat, None, 50)
    with bpy.context.temp_override(active_object=ob, selected_editable_objects=[ob, blade]):
        bpy.ops.object.join()
    a, b = Vector((-1.02, -0.30, 0.428)), Vector((0.86, 0.10, 0.475))
    rot = (b - a).to_track_quat("X", "Z").to_matrix().to_4x4()
    ob.data.transform(Matrix.Translation(a) @ rot @ Matrix.Rotation(0.10, 4, "X"))
    ob.parent = parent
    return ob


def build(out):
    im = wood_texture(out)
    n = base.Nodes("Canoe_Wood")
    t = n.new("TexImage", {"image": im})
    mat = n.finish(n.new("BsdfPrincipled", Base_Color=t.outputs[0], Roughness=0.62, Metallic=0.0).outputs[0])
    root = bpy.data.objects.new("CanoeLowPoly", None)
    bpy.context.scene.collection.objects.link(root)
    return root, [build_canoe(mat, root), build_paddle(mat, root), build_rope(mat, root)]


CAMERAS = {
    "side": ((-3.3, -6.6, 3.0), (0.05, 0.0, 0.33), 56),
    "top": ((4.1, -4.6, 4.2), (0.05, 0.0, 0.28), 54),
    "stern": ((-5.6, -3.0, 2.3), (-0.1, 0.0, 0.32), 56),
}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--render", nargs="*", default=[], choices=list(CAMERAS))
    ap.add_argument("--samples", type=int, default=32)
    ap.add_argument("--scale", type=int, default=100)
    args = ap.parse_args(argv)
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    base.setup_render(args.samples)
    root, obs = build(out)
    total = 0
    for o in obs:
        o.data.calc_loop_triangles()
        total += len(o.data.loop_triangles)
        print(f"  {o.name}: {len(o.data.loop_triangles)} triangles")
    print("  total:", total)
    bpy.ops.export_scene.gltf(filepath=os.path.join(out, "canoe_lowpoly.glb"), export_format="GLB")
    # The studio of the net, with its floor raised to the keel.
    base.build_studio()
    for o in bpy.context.scene.objects:
        if o.type == "LIGHT":
            o.visible_camera = o.visible_glossy = False
    rim = bpy.data.objects["Rim"]            # keep it clear of the wall
    rim.location = (1.4, 2.4, 4.4)
    rim.rotation_euler = (Vector((0, 0, 0.3)) - rim.location).to_track_quat("-Z", "Y").to_euler()
    rim.data.energy = 330
    low = bpy.data.objects["Rim low"]
    low.location = (-4.2, 3.0, 3.0)
    low.rotation_euler = (Vector((0, 0, 0.3)) - low.location).to_track_quat("-Z", "Y").to_euler()
    bpy.data.objects["Backdrop"].location.z = 2.15 - 0.085
    sc = bpy.context.scene
    for name, (loc, target, lens) in CAMERAS.items():
        cam = bpy.data.objects.new(f"Camera {name}", bpy.data.cameras.new(name))
        cam.data.lens = lens
        cam.location = loc
        cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        sc.collection.objects.link(cam)
    sc.camera = bpy.data.objects["Camera side"]
    sc.render.resolution_x, sc.render.resolution_y = 1500, 1000
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "canoe_lowpoly.blend"), compress=True)
    for name in args.render:
        sc.camera = bpy.data.objects[f"Camera {name}"]
        sc.render.resolution_percentage = args.scale
        sc.render.filepath = os.path.join(out, f"canoe_{name}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
