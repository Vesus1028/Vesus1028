"""Big trees for the bird game, one .glb each, ready for Roblox.

    python build_trees.py --out out                     # all trees and the light versions
    python build_trees.py --out out --only coqueiro

1 unit = 1 stud, Z up, base at z = 0 (roots go a little under the ground).
Trunk and leaves are separate meshes, so the leaves can move and have no collision.
"""
import argparse
import math
import os

import bpy
import numpy as np
from mathutils import Vector, noise as mnoise

import paint

TAU, TIPS = math.tau, paint.TIPS
rng = np.random.default_rng(1)
Q = 1.0                                           # 1 normal, below 1 light version
UP = np.array([0, 0, 1.0])


def A(*v):
    return np.array(v, float)


def unit(v):
    v = np.asarray(v, float)
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)


def ss(a, b, x):
    return paint.sm(a, b, np.asarray(x, float))


def fb(p, s=1.0, o=3):
    return mnoise.fractal(Vector(p) * s, 1.0, 2.0, o)


def spline(pts, n):
    p = np.asarray(pts, float)
    p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for t in np.linspace(0, len(p) - 3 - 1e-6, n):
        i, f = int(t) + 1, t - int(t)
        a, b, c, d = p[i - 1:i + 3]
        out.append(0.5 * (2 * b + (c - a) * f + (2 * a - 5 * b + 4 * c - d) * f * f + (3 * b - a - 3 * c + d) * f ** 3))
    return np.array(out)


# ------------------------------------------------------------------ meshes
class Geo:
    def __init__(self):
        self.v, self.uv, self.nr, self.f, self.n = [], [], [], [], 0

    def add(self, v, uv, nr, f):
        self.v.append(np.asarray(v, float).reshape(-1, 3))
        self.uv.append(np.asarray(uv, float).reshape(-1, 2))
        self.nr.append(unit(np.asarray(nr, float).reshape(-1, 3)))
        self.f += [[i + self.n for i in q] for q in f]
        self.n += len(self.v[-1])

    def grid(self, P, uv, C):
        """P[i, j] closed in j (last column repeats the first). C: centre of each point, to know the outside."""
        a, b = P.shape[:2]
        di = np.gradient(P, axis=0)
        e = np.concatenate([P[:, -2:-1], P, P[:, 1:2]], 1)
        n = unit(np.cross(di, e[:, 2:] - e[:, :-2]))
        out = P - C
        flip = (n * out).sum() < 0
        n = -n if flip else n
        bad = np.linalg.norm(np.cross(di, e[:, 2:] - e[:, :-2]), axis=-1) < 1e-9
        n[bad] = unit(out + 1e-9)[bad]
        f = []
        for i in range(a - 1):
            for j in range(b - 1):
                q = [i * b + j, i * b + j + 1, (i + 1) * b + j + 1, (i + 1) * b + j]
                f.append(q if flip else q[::-1])
        self.add(P, uv, n, f)

    def tube(self, path, rad, sides=8, tile=7.0, wob=0.0, shape=None, cap=True):
        path = np.asarray(path, float)
        rad = np.broadcast_to(np.asarray(rad, float), len(path)).copy()
        sides = max(4, int(round(sides * (0.45 + 0.55 * Q))))
        t = unit(np.gradient(path, axis=0))
        s = unit(np.cross(t[0], A(0.31, 1, 0.12)))
        S_ = []
        for x in t:                                # frame that does not twist
            s = unit(s - x * (s @ x))
            S_.append(s)
        S_ = np.array(S_)
        U = np.cross(t, S_)
        an = np.linspace(0, TAU, sides + 1)
        ln = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
        r = np.repeat(rad[:, None], sides + 1, 1)
        if wob:
            k = rng.uniform(-wob, wob, (len(path), sides + 1))
            k[:, -1] = k[:, 0]
            r *= 1 + k
        if shape is not None:
            r = r * shape(an[None], ln[:, None])
        P = path[:, None] + (r * np.cos(an))[..., None] * S_[:, None] + (r * np.sin(an))[..., None] * U[:, None]
        nu = max(1, round(TAU * rad.mean() / tile))
        uv = np.stack(np.broadcast_arrays(an[None] / TAU * nu, ln[:, None] / tile + rng.uniform()), -1)
        self.grid(P, uv, path[:, None])
        if cap:
            c = path[-1] + t[-1] * rad[-1] * 0.4
            m = sides
            ring = P[-1, :-1]
            f = [[i, (i + 1) % m, m] for i in range(m)]
            if np.cross(ring[1] - ring[0], c - ring[0]) @ (ring[0] - path[-1]) < 0:
                f = [q[::-1] for q in f]
            self.add(np.vstack([ring, c]), np.vstack([uv[-1, :-1], uv[-1, 0] + 0.1]), np.vstack([ring - path[-1] + t[-1] * rad[-1] * 0.4, t[-1]]), f)

    def ball(self, c, r, uvbox, a=9, b=7, bump=0.0, col=None):
        """Lumpy ball with the picture uvbox = (u0, v0, u1, v1) around it."""
        a, b = max(6, int(a * (0.6 + 0.4 * Q))), max(5, int(b * (0.7 + 0.3 * Q)))
        th, ph = np.linspace(0.02, math.pi - 0.02, b), np.linspace(0, TAU, a + 1)
        d = np.stack([np.sin(th)[:, None] * np.cos(ph), np.sin(th)[:, None] * np.sin(ph), np.cos(th)[:, None] * np.ones(a + 1)], -1)
        off = rng.uniform(0, 50, 3)
        k = 1 + bump * np.array([[fb(q + off, 1.3) for q in row] for row in d])
        k[:, -1] = k[:, 0]
        u0, v0, u1, v1 = uvbox
        uv = np.stack(np.broadcast_arrays(u0 + (u1 - u0) * ph / TAU, (v0 + (v1 - v0) * (1 - th / math.pi))[:, None]), -1)
        self.grid(np.asarray(c) + d * np.asarray(r) * k[..., None], uv, np.asarray(c)[None, None])

    def build(self, name, mat):
        me = bpy.data.meshes.new(name)
        v = np.concatenate(self.v)
        me.from_pydata(v.tolist(), [], self.f)
        li = np.zeros(len(me.loops), np.int32)
        me.loops.foreach_get("vertex_index", li)
        me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.concatenate(self.uv)[li].astype(np.float32).ravel())
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        me.normals_split_custom_set_from_vertices(np.concatenate(self.nr).tolist())
        me.materials.append(mat)
        me.calc_loop_triangles()
        o = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(o)
        return o


# ------------------------------------------------------------------ leaves
def tuft(g, p, n, size, tone, shade_n, valley=0.46, both=False):
    """Star of leaves. The points follow the leaves painted in the atlas."""
    n = unit(n)
    s = unit(np.cross(n, unit(rng.normal(size=3))))
    u = np.cross(n, s)
    k = int(np.clip(tone * 8 + rng.uniform(-0.8, 0.8), 0, 7))
    cu, cv = (k % 4 + 0.5) / 4, 1 - (k // 4 + 0.5) / 4
    an = np.arange(2 * TIPS) / (2 * TIPS) * TAU
    rr = np.where(np.arange(2 * TIPS) % 2 == 0, 1.0, valley)
    ln = rr * np.where(np.arange(2 * TIPS) % 2 == 0, rng.uniform(0.82, 1.15, 2 * TIPS), 1)
    z = np.where(np.arange(2 * TIPS) % 2 == 0, rng.uniform(-0.38, 0.05, 2 * TIPS), 0.0)
    P = p + size * ((ln * np.cos(an))[:, None] * s + (ln * np.sin(an))[:, None] * u + z[:, None] * n)
    uv = np.c_[cu + rr * np.cos(an) * 0.121, cv - rr * np.sin(an) * 0.121]
    N = unit(shade_n + 0.35 * unit(P - p) + 0.25 * n)
    f = [[i, (i + 1) % (2 * TIPS), 2 * TIPS] for i in range(2 * TIPS)]
    g.add(np.vstack([P, p + n * size * 0.16]), np.vstack([uv, [cu, cv]]), np.vstack([N, shade_n]), f)
    if both:
        g.add(np.vstack([P, p + n * size * 0.16]), np.vstack([uv, [cu, cv]]), np.vstack([unit(0.6 * UP - N), 0.6 * UP - shade_n]), [q[::-1] for q in f])


def canopy(g, blobs, size, density, core=0.80, low=0.45, bump=0.55, valley=0.46):
    """blobs: (centre, radii). Dark lumpy cores with tufts over them."""
    C = np.array([b[0] for b in blobs])
    R = np.array([np.broadcast_to(b[1], 3) for b in blobs], float)
    mid, zmin, zmax = C.mean(0), (C - R)[:, 2].min(), (C + R)[:, 2].max()
    size = size * (1 + 0.55 * (1 - Q))
    for c, r in zip(C, R):
        if core:
            g.ball(c, r * core, (0.0, 0.01, 1.0, 0.49), 9, 7, bump)
        m = max(6, int(density * (r[0] * r[1] + r[0] * r[2] + r[1] * r[2]) * 4.2 / size ** 2 * (0.25 + 0.75 * Q)))
        i = np.arange(m) + 0.5
        ph, z = i * 2.399963, 1 - 2 * i / m
        d = np.c_[np.sqrt(1 - z * z) * np.cos(ph), np.sqrt(1 - z * z) * np.sin(ph), z]
        for q in d:
            q = unit(q + rng.normal(0, 0.10, 3))
            if q[2] < -0.35 and rng.uniform() > low:
                continue
            p = c + q * r * rng.uniform(0.80, 1.05)
            if (np.sum(((p - C) / (R * 0.80)) ** 2, 1) < 1).any():
                continue
            nrm = unit(q / r)
            sh = unit(0.6 * nrm + 0.5 * unit(p - mid) + 0.25 * UP)
            tone = 0.20 + 0.55 * (p[2] - zmin) / (zmax - zmin) + 0.28 * q[2]
            tuft(g, p, unit(nrm + 0.45 * rng.normal(size=3) * 0.8 + 0.15 * UP), size * rng.uniform(0.8, 1.25), tone, sh, valley)


def blade(g, p, d, n, ln, wd, col, droop, both=True):
    """One long leaf with 3 triangles on each side."""
    d, n = unit(d), unit(n)
    s = unit(np.cross(d, n))
    m, e = p + d * ln * 0.45 - UP * droop * ln * 0.12, p + d * ln * 0.94 - UP * droop * ln * 0.55
    P = np.array([p - s * wd * 0.28, p + s * wd * 0.28, m + s * wd * 0.5, m - s * wd * 0.5, e])
    u = (col + 0.5) / 8
    uv = [[u - 0.030, 0.02], [u + 0.030, 0.02], [u + 0.056, 0.45], [u - 0.056, 0.45], [u, 0.99]]
    f = [[0, 1, 2, 3], [3, 2, 4]]
    if np.cross(P[1] - P[0], P[2] - P[0]) @ n < 0:
        f = [q[::-1] for q in f]
    k = [n - s * 0.3, n + s * 0.3, n + s * 0.35, n - s * 0.35, n + d * 0.4]
    g.add(P, uv, k, f)
    if both:
        g.add(P, uv, [unit(-x + 0.9 * UP) for x in k], [q[::-1] for q in f])


def frond(g, st, o, az, el, L, drop, pairs, ll, lw, col, twist=0.0, fold=0.35, r0=0.16, pw=1.25, least=8, n=9):
    """Leaf of palm or fern: a curved rib with many blades."""
    e = el - drop * np.linspace(0, 1, n) ** pw
    h = A(math.cos(az), math.sin(az), 0)
    side0 = A(-math.sin(az), math.cos(az), 0)
    step = (np.cos(e)[:, None] * h + np.sin(e)[:, None] * UP + side0 * twist * np.linspace(0, 1, n)[:, None]) * L / n
    path = np.vstack([o, o + np.cumsum(step, 0)])
    g_t = np.linspace(0, 1, len(path))
    st.tube(path, np.interp(g_t, [0, 0.12, 1], [r0 * 1.9, r0, r0 * 0.15]), 5, 5.0, cap=False)
    pairs = max(least, int(pairs * (0.35 + 0.65 * Q)))
    lw = lw * (1 + 0.75 * (1 - Q))
    for i in range(pairs):
        t = 0.13 + 0.86 * (i + 0.5) / pairs
        p = np.array([np.interp(t, g_t, path[:, k]) for k in range(3)])
        q = np.array([np.interp(min(t + 0.04, 1), g_t, path[:, k]) for k in range(3)]) - np.array([np.interp(t - 0.04, g_t, path[:, k]) for k in range(3)])
        d = unit(q)
        s = unit(np.cross(d, UP) if abs(d[2]) < 0.97 else side0)
        up = unit(np.cross(s, d))
        w = (math.sin(math.pi * min(0.20 + 0.74 * t, 1)) ** 0.7) * rng.uniform(0.92, 1.06)
        for sg in (-1, 1):
            dr = unit(s * sg + d * (0.35 + 0.75 * t) + up * fold)
            c = col if rng.uniform() < 0.75 else int(rng.integers(0, 6)) if col < 6 else col
            blade(g, p + d * rng.uniform(-0.06, 0.06), dr, unit(up - s * sg * fold), ll * w, lw * (0.55 + 0.45 * w), c, 0.55 + 0.35 * rng.uniform())


def limb(p, d, L, n, wander=0.12, up=0.0):
    """Path that grows with small changes of direction."""
    out, d = [np.asarray(p, float)], unit(d)
    for _ in range(n):
        d = unit(d + rng.normal(0, wander, 3) + UP * up / n)
        out.append(out[-1] + d * L / n)
    return spline(out, max(4, int((n + 1) * (0.8 + 0.7 * Q))))


def flare(n, k, z0, seed=0.0, sharp=2.0, wave=0.10):
    """Roots around the base: n lobes that disappear with the height."""
    ph = [seed + 1.7 * i for i in range(3)]

    def f(a, z):
        lob = np.clip(0.5 + 0.5 * np.cos(n * a + ph[0] + 0.5 * np.sin(a + ph[1])), 0, 1) ** sharp
        big = 0.75 + 0.35 * np.sin(2 * a + ph[2])
        return 1 + np.exp(-np.maximum(z, 0) / z0) * k * (0.22 + lob * big) + wave * np.sin(3 * a + ph[1] + z * 0.10) * np.sin(2 * a + z * 0.07)
    return f


def trunk(g, pts, r, sides, n, shape=None, tile=7.0):
    path = spline(pts, n)
    # More rings near the ground, where the roots open
    t = np.linspace(0, 1, n) ** 1.7
    s = np.linspace(0, 1, n)
    path = np.stack([np.interp(t, s, path[:, i]) for i in range(3)], -1)
    g.tube(path, np.interp(t, np.linspace(0, 1, len(r)), r), sides, tile, shape=shape)
    return path, t


def at(path, t, k):
    return np.array([np.interp(k, t, path[:, i]) for i in range(3)])


# ------------------------------------------------------------------- trees
def coqueiro():
    b, l, c = Geo(), Geo(), Geo()
    path = spline([(0, 0, -1), (0.9, 0, 5), (3.4, 0.2, 15), (5.6, 0.1, 26), (6.4, 0, 36)], 20)
    z = path[:, 2]
    r = np.interp(z, [-1, 0.6, 2.5, 6, 30, 36], [2.1, 1.75, 1.25, 0.98, 0.72, 0.80])
    b.tube(path, r * (1 + 0.035 * np.sin(np.arange(20) * 2.4)), 12, 6.0, 0.02)
    top = path[-1]
    st = b
    n = max(11, int(19 * (0.5 + 0.5 * Q)))
    for i in range(n):
        k = i / (n - 1)                            # young leaves on top, old ones hang
        frond(l, st, top + A(0, 0, 0.5 - 0.7 * k), i * 2.399963 + rng.uniform(-0.15, 0.15), 1.25 - 1.20 * k, rng.uniform(13.5, 16.5) * (0.80 + 0.2 * min(k * 3, 1)), 1.25 + 0.55 * k + rng.uniform(-0.1, 0.15), 25, 4.6, 0.62, 6 if k > 0.93 else int(rng.integers(0, 6)), rng.uniform(-0.25, 0.25))
    for i in range(2):
        frond(l, st, top - A(0, 0, 0.4), 1.0 + i * 2.7, -0.75, 11, 0.75, 16, 3.4, 0.55, 7)
    for i in range(9):
        a = i * 2.4
        p = top + A(math.cos(a) * rng.uniform(1.0, 1.45), math.sin(a) * rng.uniform(1.0, 1.45), -0.75 - 0.75 * (i % 3) / 2)
        k = i % 4
        c.ball(p, (0.62, 0.62, 0.76), ((k * 2 + 0.2) / 8, 0.1, (k * 2 + 1.8) / 8, 0.9), 8, 7)
    return {"Tronco": (b, "coqueiro"), "Folhas": (l, "palma"), "Cocos": (c, "coco")}


def spread(b, base, dirs, L, r, wander=0.13, up=0.25, sub=3, subl=0.55, n=5, sides=7):
    """Big branches with smaller ones. Returns the ends."""
    ends = []
    for p, d in zip(base, dirs):
        ll = L * rng.uniform(0.85, 1.12)
        q = limb(p, d, ll, n, wander, up)
        t = np.linspace(0, 1, len(q))
        b.tube(q, np.interp(t, [0, 0.12, 1], [r * 1.30, r, r * 0.34]), sides, 6.0, 0.03)
        ends.append(q[-1])
        for j in range(sub):
            k = 0.45 + 0.42 * j / max(sub - 1, 1)
            o = at(q, t, k)
            dd = unit(unit(q[-1] - q[0]) + unit(rng.normal(size=3)) * 0.85 + UP * 0.35 * up)
            w = limb(o, dd, ll * subl * rng.uniform(0.8, 1.1), 4, wander, up)
            b.tube(w, np.linspace(r * 0.46, r * 0.14, len(w)), max(5, sides - 2), 6.0)
            ends.append(w[-1])
    return ends


def ring_dirs(n, el, jit=0.15, a0=0.0):
    return [unit(A(math.cos(a), math.sin(a), math.tan(el + rng.uniform(-jit, jit)))) for a in a0 + np.arange(n) / n * TAU + rng.uniform(-0.25, 0.25, n)]


def crown(b, c, R, n, r, path, t, k0, k1, br, flat=0.8, low=-0.30):
    """Round crown: balls of leaves over a dome, each one held by a branch of the trunk."""
    i = np.arange(n) + 0.5
    z = 1 - i / n * (1 - low)
    ph = i * 2.399963 + 0.4
    q = np.sqrt(1 - z * z)
    blobs = []
    for j in range(n):
        d = A(q[j] * math.cos(ph[j]), q[j] * math.sin(ph[j]), z[j])
        p = c + d * R * rng.uniform(0.82, 1.08)
        w = r * rng.uniform(0.82, 1.2)
        blobs.append((p, w * A(1.12, 1.12, flat)))
        o = at(path, t, k0 + (k1 - k0) * (z[j] - low) / (1 - low))
        m = (o + p) / 2 + A(0, 0, -0.10 * np.linalg.norm(p - o)) + rng.normal(0, 0.5, 3)
        if j % 2 == 0 or z[j] < 0.35:
            w = spline([o, m, p - A(0, 0, r * 0.15)], 8)
            b.tube(w, np.interp(np.linspace(0, 1, len(w)), [0, 0.15, 1], [br * 1.3, br, br * 0.35]), 7, 6.0, 0.03)
    return blobs + [(c + A(0, 0, R[2] * 0.12), R * A(0.72, 0.72, 0.70))]


def carvalho():
    b, l = Geo(), Geo()
    path, t = trunk(b, [(0, 0, -1.2), (0.3, 0.2, 5), (-0.5, 0.5, 12), (0.2, -0.2, 19), (0.6, 0.2, 26)], [2.5, 2.25, 2.0, 1.6, 0.8], 18, 15, flare(6, 0.95, 2.6, 0.4, 1.6))
    blobs = crown(b, path[-1] + A(0, 0, 1.0), A(11.5, 11.5, 9.0), 17, 4.7, path, t, 0.50, 0.95, 0.85)
    canopy(l, blobs, 1.75, 0.78, 0.84)
    return {"Tronco": (b, "carvalho"), "Folhas": (l, "carvalho_f")}


def nest(g, c, r):
    """Nest of the tuiuiu, the big bird of the Pantanal."""
    g.ball(c - A(0, 0, r * 0.18), (r, r, r * 0.42), (0, 0, 1.5, 0.6), 12, 6, 0.25)
    for i in range(int(46 * (0.4 + 0.6 * Q))):
        a, h = rng.uniform(0, TAU), rng.uniform(-0.28, 0.26) * r
        o = c + A(math.cos(a) * r * 0.90, math.sin(a) * r * 0.90, h)
        d = unit(A(-math.sin(a), math.cos(a), rng.uniform(-0.25, 0.25)) + 0.35 * rng.normal(size=3))
        ln = r * rng.uniform(0.45, 0.9)
        g.tube([o - d * ln, o + A(math.cos(a), math.sin(a), 0) * r * 0.10, o + d * ln], [0.05, 0.09, 0.03], 4, 5, cap=False)


def ipe():
    b, l, k = Geo(), Geo(), Geo()
    path, t = trunk(b, [(0, 0, -1.2), (-0.5, 0, 6), (0.8, 0.3, 14), (0.1, 0.8, 22), (1.0, 0.2, 31)], [1.75, 1.45, 1.25, 1.0, 0.55], 15, 14, flare(5, 1.0, 2.2, 1.0, 1.8))
    blobs = crown(b, path[-1] - A(0, 0, 1.0), A(12.5, 12.5, 8.6), 25, 3.7, path, t, 0.44, 0.95, 0.52, 0.72)[:-1]
    blobs.append((path[-1] + A(0, 0, 1), A(6, 6, 4)))
    canopy(l, blobs, 1.45, 0.52, 0.76, 0.9, 0.9, 0.80)
    # The nest sits on a fork of its own, over the crown
    f = limb(at(path, t, 0.93), A(0.35, -0.50, 1.0), 12.6, 4, 0.05, 0.3)
    b.tube(f, np.linspace(0.55, 0.42, len(f)), 7, 6)
    for a in range(4):
        q = f[-1] + A(math.cos(a * 1.57), math.sin(a * 1.57), 0.55) * 1.9
        b.tube([f[-1] - A(0, 0, 0.8), (f[-1] + q) / 2 - A(0, 0, 0.3), q], [0.34, 0.25, 0.12], 5, 6)
    nest(k, f[-1] + A(0, 0, 0.9), 2.9)
    return {"Tronco": (b, "ipe"), "Flores": (l, "ipe_f"), "Ninho": (k, "acacia")}


def sumauma():
    b, l, v = Geo(), Geo(), Geo()
    n = 7
    ph = 0.3

    def fins(a, z):                                # tall thin roots like walls
        z = np.maximum(z - 1.2, 0)
        w = np.abs((n * a / TAU + ph) % 1 - 0.5) * 2
        size = 0.78 + 0.32 * np.sin(2.1 * np.floor(n * a / TAU + ph) % n * 1.7)
        fin = np.maximum(1 - w / 0.52, 0) ** 1.25
        return 1 + 2.7 * fin * size * np.maximum(1 - z / (15 * size), 0) ** 1.9 + 0.55 * np.exp(-z / 3) * (w < 2) * 0.4 + 0.05 * np.sin(3 * a + z * 0.08)
    path, t = trunk(b, [(0, 0, -1.2), (0, 0.2, 18), (0.8, 0, 36), (0.2, 0.4, 52), (0.6, 0, 66)], [3.6, 3.1, 2.8, 2.4, 1.1], 70, 22, fins, 9.0)
    blobs = crown(b, path[-1] + A(0, 0, -2.5), A(27, 27, 12.5), 22, 8.2, path, t, 0.66, 0.97, 1.25, 0.58, -0.12)
    ends = [x[0] for x in blobs[:-1] if x[0][2] < path[-1][2] + 5]
    canopy(l, blobs, 2.9, 0.60, 0.84, 0.4)
    # Vines: some hang, others go around the trunk
    for i in range(9 if Q > 0.7 else 4):
        e = ends[(i * 5) % len(ends)] * A(0.86, 0.86, 1) - A(0, 0, 2)
        L = rng.uniform(22, 44)
        p = [e, e + A(rng.uniform(-1, 1), rng.uniform(-1, 1), -L * 0.35), e + A(rng.uniform(-2, 2), rng.uniform(-2, 2), -L * 0.7), e + A(rng.uniform(-1, 1), rng.uniform(-1, 1), -L)]
        b.tube(spline(p, 9), 0.17, 5, 6)
        for j in range(int(9 * Q) + 2):
            q = spline(p, 40)[int(rng.integers(6, 40))]
            tuft(l, q, unit(rng.normal(size=3) + UP * 0.4), rng.uniform(0.7, 1.1), 0.45, unit(q * A(1, 1, 0) + UP * 9))
    # Bromeliads and ferns on the big branches
    for i in range(10 if Q > 0.7 else 4):
        o = at(path, t, 0.70 + 0.035 * (i % 8)) + unit(A(math.cos(i * 2.4), math.sin(i * 2.4), 0)) * 2.4
        for j in range(9):
            a = j * TAU / 9
            blade(v, o, unit(A(math.cos(a), math.sin(a), 1.1)), unit(A(-math.cos(a), -math.sin(a), 0.9)), rng.uniform(2.4, 3.6), 0.55, j % 6, 0.9)
    return {"Tronco": (b, "sumauma"), "Folhas": (l, "sumauma_f"), "Bromelias": (v, "palma")}


def acacia():
    b, l, k = Geo(), Geo(), Geo()
    path, t = trunk(b, [(0, 0, -1), (0.8, 0.1, 4), (0.4, 0.6, 9), (1.6, 0.4, 13)], [1.7, 1.35, 1.2, 1.05], 14, 11, flare(5, 0.85, 1.6, 0.2, 1.7))
    o = path[-1]
    ends = []
    for d in ring_dirs(6, 0.72, 0.10):             # branches open like an umbrella
        q = spline([o - A(0, 0, 0.9), o + d * 5.5 + UP * 1.0, o + d * 11.5 + UP * 1.2, o + d * A(1.45, 1.45, 0.86) * 13.5], 10 if Q > 0.7 else 6)
        b.tube(q, np.linspace(0.80, 0.26, len(q)), 7, 6, 0.03)
        ends.append(q[-1])
        s = np.linspace(0, 1, len(q))
        for j in range(3):
            p = at(q, s, 0.42 + 0.18 * j)
            e = A(p[0] * rng.uniform(1.0, 1.5) + rng.uniform(-4, 4), p[1] * rng.uniform(1.0, 1.5) + rng.uniform(-4, 4), o[2] + 11.0 + rng.uniform(-0.6, 0.8))
            b.tube(spline([p, (p + e) / 2 + A(0, 0, 0.8), e], 6), np.linspace(0.34, 0.12, 6), 5, 6)
            ends.append(e)
    blobs = [(A(e[0], e[1], o[2] + 11.6 + rng.uniform(-0.6, 0.9)), rng.uniform(4.0, 5.8) * A(1.25, 1.25, 0.34)) for e in ends]
    blobs += [(o + A(0, 0, 13.0), A(8, 8, 2.0)), (o + A(5, -4, 12.6), A(6, 6, 1.8))]
    canopy(l, blobs, 1.65, 0.66, 0.84, 0.6, 0.5)
    for i in range(6):                             # nests of the weaver bird
        e = ends[(i * 3 + 1) % len(ends)]
        ln = rng.uniform(1.4, 2.6)
        z = o[2] + 10.4
        k.tube([(e[0], e[1], z), (e[0] + 0.1, e[1], z - ln)], 0.05, 4, 5, cap=False)
        k.ball((e[0] + 0.1, e[1], z - ln - 0.7), (0.62, 0.62, 0.95), (0, 0, 1, 0.5), 9, 8, 0.25)
        k.tube([(e[0] + 0.45, e[1], z - ln - 0.9), (e[0] + 0.55, e[1], z - ln - 1.9)], [0.32, 0.25], 7, 5)
    return {"Tronco": (b, "acacia"), "Folhas": (l, "acacia_f"), "Ninhos": (k, "palha")}


def baoba():
    b, l = Geo(), Geo()
    path, t = trunk(b, [(0, 0, -1.2), (0, 0, 7), (0.4, 0.2, 15), (0.3, 0, 23), (0.3, 0, 27)], [5.6, 5.9, 5.6, 4.6, 2.6], 26, 14, flare(8, 0.42, 2.2, 0.6, 1.4, 0.045), 9.0)
    o = [at(path, t, 0.86) + unit(d * A(1, 1, 0)) * 2.4 for d in ring_dirs(8, 0.1)]
    d = [unit(unit((p - path[-1]) * A(1, 1, 0)) + UP * rng.uniform(0.55, 1.15)) for p in o]
    ends = spread(b, o, d, 13, 1.35, 0.20, 0.35, 4, 0.62, 5, 8)
    ends += spread(b, [path[-1] - A(0, 0, 1.5)] * 2, [A(0.35, 0.2, 1), A(-0.4, -0.2, 1)], 12, 1.3, 0.2, 0.2, 3, 0.6, 5, 8)
    blobs = [(e, rng.uniform(2.3, 3.5) * A(1.25, 1.25, 0.60)) for e in ends]
    canopy(l, blobs, 1.75, 0.55, 0.74, 0.8, 0.9)
    return {"Tronco": (b, "baoba"), "Folhas": (l, "baoba_f")}


def samambaia():
    b, l = Geo(), Geo()
    path = spline([(0, 0, -1), (0.5, 0, 6), (0.2, 0.7, 16), (1.6, 0.6, 27), (2.6, 0.2, 38)], 17)
    r = np.interp(path[:, 2], [-1, 1, 5, 12, 34, 38], [3.4, 2.6, 1.75, 1.35, 1.25, 1.5])
    b.tube(path, r, 14, 7.0, 0.05)
    top = path[-1]
    n = max(12, int(20 * (0.5 + 0.5 * Q)))
    for i in range(n):
        k = i / (n - 1)
        frond(l, b, top + A(0, 0, 0.6 - 0.9 * k), i * 2.399963, 1.05 - 0.75 * k, rng.uniform(16, 19), 1.15 + 0.35 * k, 25, 5.4, 1.15, 6 if k > 0.95 else int(rng.integers(0, 6)), rng.uniform(-0.15, 0.15), 0.10, 0.20)
    for i in range(6):                             # old leaves that hang on the trunk
        frond(l, b, top - A(0, 0, 0.7), i * 1.05 + 0.4, -0.85, 9, 0.62, 13, 2.8, 0.8, 7, fold=-0.1)
    for i in range(5):                             # new leaves still rolled up
        a = i * 1.26 + 0.3
        h = A(math.cos(a), math.sin(a), 0)
        s = np.linspace(0, 1, 26)
        ang = 1.45 - 10.5 * np.maximum(s - 0.42, 0) ** 1.35
        st = np.cos(ang)[:, None] * h + np.sin(ang)[:, None] * UP
        q = top + h * 0.6 + np.cumsum(st * (rng.uniform(8.5, 11) / 26 * np.interp(s, [0, 0.45, 1], [1.5, 1.0, 0.42]))[:, None], 0)
        b.tube(q[:: 1 if Q > 0.7 else 2], np.interp(s, [0, 0.5, 1], [0.38, 0.30, 0.16])[:: 1 if Q > 0.7 else 2], 6, 5)
    return {"Tronco": (b, "samambaia"), "Folhas": (l, "feto")}


def escama():
    b, l, c = Geo(), Geo(), Geo()
    path, t = trunk(b, [(0, 0, -1.2), (0.3, 0, 14), (-0.3, 0.3, 27), (0.3, 0, 40)], [2.5, 2.05, 1.75, 1.45], 18, 14, flare(4, 1.25, 2.6, 0.5, 1.5, 0.02), 7.0)
    ends = []

    def fork(p, d, L, r, k, axis=A(0.8, 0.6, 0)):                       # each branch opens in two
        q = limb(p, d, L, 4, 0.05, 0.14)
        b.tube(q, np.linspace(r, r * 0.74, len(q)), 9 if k < 2 else 6, 6.0)
        dd = unit(q[-1] - q[-2])
        if k == 4:
            ends.append((q, dd))
            return
        s = unit(np.cross(dd, axis if k % 2 else np.cross(dd, axis)) + 0.25 * rng.normal(size=3))
        s = unit(s - dd * (s @ dd))
        w = 0.74 - 0.05 * k
        for g in (-1, 1):
            fork(q[-1] - dd * r * 0.3, unit(dd * math.cos(w) + s * g * math.sin(w)), L * 0.82, r * 0.72, k + 1, axis)
    fork(path[-1] - A(0, 0, 0.5), A(0.08, 0, 1), 9.5, 1.36, 0)
    for q, dd in ends:
        s = np.linspace(0, 1, len(q))
        m = int(58 * (0.4 + 0.6 * Q))
        for i in range(m):                         # long leaves like grass
            k = (i + 0.5) / m
            p = at(q, s, 0.15 + 0.85 * k)
            x = unit(np.cross(dd, A(0.3, 0.5, 0.8)))
            y = np.cross(dd, x)
            a = i * 2.399963
            out = x * math.cos(a) + y * math.sin(a)
            blade(l, p, unit(out + dd * (0.25 + 1.6 * k ** 3)), unit(dd - out * 0.2 + UP * 0.4), rng.uniform(4.6, 6.4), 0.55 * (1.5 - 0.5 * Q), int(rng.integers(0, 6)), 0.95 * (1 - 0.5 * k))
        if rng.uniform() < 0.75:
            o = q[-1]
            cc = spline([o, o + dd * 1.4, o + dd * 2.6], 7)
            c.tube(cc, [0.30, 0.52, 0.60, 0.56, 0.44, 0.28, 0.08], 8, 2.6)
    return {"Tronco": (b, "escama"), "Folhas": (l, "junco"), "Cones": (c, "escama")}


def fan(l, st, o, d, stalk, ln, n=15, wd=0.95, col=0):
    """Round leaf of the caranda: long blades that open like a hand fan."""
    d = unit(d)
    s = unit(np.cross(d, UP) if abs(d[2]) < 0.95 else np.cross(d, A(1, 0.3, 0)))
    up = np.cross(s, d)
    c = o + d * stalk - UP * stalk * 0.08
    st.tube([o, (o + c) / 2 + UP * stalk * 0.03, c], [0.17, 0.11, 0.09], 5, 5, cap=False)
    n = max(8, int(n * (0.4 + 0.6 * Q)))
    for i in range(n):
        a = (i / (n - 1) - 0.5) * 4.3
        dr = unit(d * math.cos(a) + s * math.sin(a) + up * (0.10 + 0.12 * abs(math.sin(a))))
        blade(l, c, dr, unit(up - d * 0.2 * math.cos(a)), ln * (0.80 + 0.20 * math.cos(a)) * rng.uniform(0.94, 1.05), wd * (1.6 - 0.6 * Q), col, 0.45)


def amendoeira():
    b, l = Geo(), Geo()
    path, t = trunk(b, [(0, 0, -1), (0.4, 0.2, 9), (-0.2, 0.4, 19), (0.4, 0, 29), (0.3, 0, 36)], [1.75, 1.35, 1.1, 0.75, 0.3], 15, 15, flare(5, 0.9, 2.0, 0.8, 1.6))
    blobs = []
    for k, (z, R, n) in enumerate(((13.5, 16, 7), (21, 13.5, 6), (28, 9.5, 5), (33.5, 5, 4))):
        o = np.array([np.interp(z, path[:, 2], path[:, i]) for i in range(3)])
        for d in ring_dirs(n, 0.10, 0.05, k * 0.55):   # floors of flat branches
            L = R * rng.uniform(0.85, 1.1)
            q = spline([o - A(0, 0, 0.6), o + d * L * 0.5 + UP * 0.9, o + d * L + UP * 0.8], 7)
            b.tube(q, np.linspace(0.62 - 0.11 * k, 0.14, 7), 6, 6, 0.03)
            for f in ((0.62, 0.95) if R > 8 else (0.8,)):
                w = R * 0.245 * rng.uniform(0.9, 1.15) + 0.6
                blobs.append((o + d * L * f + UP * 1.5 + A(*rng.uniform(-1, 1, 2), 0), w * A(1.15, 1.15, 0.36)))
    canopy(l, blobs, 1.85, 0.66, 0.80, 0.5, 0.5)
    return {"Tronco": (b, "ipe"), "Folhas": (l, "amendoeira_f")}


def mangue():
    b, l = Geo(), Geo()
    pts = [(0, 0, 7), (0.5, 0.3, 14), (-0.4, 0.2, 21), (0.6, 0, 28)]
    path = spline(pts, 12)
    t = np.linspace(0, 1, 12)
    b.tube(path, np.interp(t, [0, 0.3, 1], [1.35, 1.15, 0.55]), 12, 6, 0.03)
    n = 15
    for i in range(n):                             # roots like stilts, they go into the mud
        a = i / n * TAU + rng.uniform(-0.2, 0.2)
        z, R = rng.uniform(7.2, 13.0), rng.uniform(5.0, 10.5)
        o = np.array([np.interp(z, path[:, 2], path[:, k]) for k in range(3)])
        h = A(math.cos(a), math.sin(a), 0)
        q = spline([o, o + h * R * 0.42 + UP * 0.2, h * R * 0.85 + UP * z * 0.45, h * R - UP * 1.2], 10)
        b.tube(q, np.linspace(0.52, 0.27, 10) * rng.uniform(0.8, 1.15), 6, 6, 0.04)
        if i % 2 == 0:                             # some roots open in two
            j, a2 = q[5], a + rng.choice([-1, 1]) * 0.42
            e = A(math.cos(a2) * R * 1.05, math.sin(a2) * R * 1.05, -1.2)
            b.tube(spline([j, (j + e) / 2 + h * 0.8 + UP * 0.9, e], 6), np.linspace(0.30, 0.20, 6), 5, 6)
    blobs = crown(b, path[-1] + A(0, 0, 0.5), A(11.5, 11.5, 7.0), 18, 4.1, path, t, 0.35, 0.95, 0.62, 0.74)
    canopy(l, blobs, 1.7, 0.70, 0.82)
    for i in range(4):                             # thin roots that hang from the crown
        p = blobs[i * 2 + 3][0]
        b.tube(spline([p, p - UP * p[2] * 0.3 + A(*rng.uniform(-1, 1, 2), 0), p - UP * p[2] * rng.uniform(0.45, 0.62) + A(*rng.uniform(-1.5, 1.5, 2), 0)], 6), np.linspace(0.17, 0.06, 6), 4, 5)
    return {"Tronco": (b, "ipe"), "Folhas": (l, "mangue_f")}


def araucaria():
    b, l, c = Geo(), Geo(), Geo()
    path, t = trunk(b, [(0, 0, -1), (0.2, 0, 16), (-0.2, 0.2, 34), (0.1, 0, 52)], [2.0, 1.6, 1.3, 0.8], 14, 13, flare(5, 0.6, 1.8, 0.3, 1.5, 0.03))
    blobs = []
    for k, (z, R, n) in enumerate(((35, 13, 8), (40, 16.5, 10), (45, 13, 9), (49, 9, 8))):
        o = np.array([np.interp(z, path[:, 2], path[:, i]) for i in range(3)])
        for d in ring_dirs(n, 0.0, 0.03, k * 0.4):     # arms of a candlestick
            L, H = R * rng.uniform(0.88, 1.08), (51.5 - z) * (0.72 if k < 3 else 0.9) + 1.5
            q = spline([o, o + d * L * 0.45 - UP * 0.7, o + d * L * 0.86 + UP * H * 0.30, o + d * L + UP * H], 9)
            b.tube(q, np.linspace(0.50 - 0.05 * k, 0.17, 9), 6, 6, 0.03)
            blobs.append((q[-1] + UP * 0.5, rng.uniform(3.0, 4.1) * A(1.2, 1.2, 0.44)))
            if k in (1, 2):
                blobs.append((q[6] + A(*rng.uniform(-1, 1, 2), 0.9), 2.3 * A(1.1, 1.1, 0.5)))
    blobs.append((path[-1] + UP * 2.2, A(6.5, 6.5, 2.4)))
    canopy(l, blobs, 1.85, 0.50, 0.80, 0.7, 0.5)
    for i in range(7):                             # pinhas
        c.ball(blobs[i * 5 + 2][0] + UP * 2.0, (0.85, 0.85, 0.9), (0, 0, 2, 1), 8, 7, 0.05)
    return {"Tronco": (b, "carvalho"), "Folhas": (l, "araucaria_f"), "Pinhas": (c, "samambaia")}


def salgueiro():
    b, l, v = Geo(), Geo(), Geo()
    path, t = trunk(b, [(0, 0, -1.2), (0.8, 0, 5), (0, 0.6, 12), (0.8, 0.2, 19), (0.6, 0, 25)], [2.5, 2.05, 1.8, 1.3, 0.7], 17, 13, flare(6, 0.85, 2.2, 1.2, 1.6))
    R = A(12.5, 12.5, 7.0)
    blobs = crown(b, path[-1] + UP * 2.0, R, 16, 4.6, path, t, 0.45, 0.95, 0.85, 0.72, -0.05)
    canopy(l, blobs, 1.8, 0.60, 0.80, 0.5)
    n = int(56 * (0.35 + 0.65 * Q))
    for i in range(n):                             # curtains of leaves almost to the ground
        a, k = i * 2.399963, 0.55 + 0.55 * ((i * 0.618) % 1)
        o = path[-1] + UP * (2.0 + 5.2 * math.sqrt(max(0, 1 - min(k * 0.92, 1) ** 2))) + A(math.cos(a), math.sin(a), 0) * R[0] * k * 1.02
        frond(v, b, o, a, 0.45, rng.uniform(15, 24) * (0.72 + 0.28 * k), 1.93, 16, 2.1, 0.55 * (1.3 - 0.3 * Q), int(rng.integers(0, 6)), rng.uniform(-0.15, 0.15), 0.1, 0.075, 0.28, 8, 6)
    return {"Tronco": (b, "carvalho"), "Folhas": (l, "salgueiro_f"), "Ramos": (v, "junco")}


def caranda():
    b, l = Geo(), Geo()
    path = spline([(0, 0, -1), (-0.3, 0, 10), (0.4, 0.2, 22), (0.3, 0, 35)], 16)
    b.tube(path, np.interp(path[:, 2], [-1, 1, 4, 20, 35], [1.75, 1.4, 1.05, 0.92, 0.85]), 12, 5.0, 0.03)
    for i in range(int(64 * (0.4 + 0.6 * Q))):     # old leaf bases near the top
        z = 22 + 13 * (i / 64 / (0.4 + 0.6 * Q))
        a = i * 2.399963
        o = np.array([np.interp(z, path[:, 2], path[:, k]) for k in range(3)]) + A(math.cos(a), math.sin(a), 0) * 0.75
        b.tube([o, o + A(math.cos(a) * 0.75, math.sin(a) * 0.75, 0.95)], [0.27, 0.13], 4, 5)
    n = max(17, int(30 * (0.4 + 0.6 * Q)))
    for i in range(n):
        k = (i + 0.5) / n
        z = 0.98 - 1.50 * k
        a = i * 2.399963
        q = math.sqrt(1 - z * z)
        fan(l, b, path[-1] + UP * (0.6 - 0.9 * k), A(q * math.cos(a), q * math.sin(a), z), rng.uniform(4.2, 5.2), rng.uniform(4.0, 4.8), 15, 1.0, 7 if k > 0.95 else 6 if k > 0.88 else int(rng.integers(0, 6)))
    return {"Tronco": (b, "coqueiro"), "Folhas": (l, "palma")}


def manduvi():
    from mathutils.bvhtree import BVHTree
    b, l, k = Geo(), Geo(), Geo()
    path, t = trunk(b, [(0, 0, -1.2), (-0.6, 0, 8), (0.3, 0.4, 19), (-0.4, 0, 29), (0.4, 0.2, 38)], [2.7, 2.35, 2.05, 1.6, 0.7], 20, 18, flare(5, 1.15, 3.0, 0.9, 1.5, 0.05), 8.0)
    tree = BVHTree.FromPolygons(np.concatenate(b.v).tolist(), b.f)
    cx = np.interp(17.5, path[:, 2], path[:, 0])
    ring = []
    for a in np.linspace(0, TAU, 19):              # door of the macaw nest
        x, z = cx + 0.95 * math.cos(a), 17.5 + 1.45 * math.sin(a)
        hit = tree.ray_cast(Vector((x, -20, z)), Vector((0, 1, 0)))[0]
        ring.append(A(x, hit.y if hit else -1.2, z))
    ring = np.array(ring)
    ring[-1] = ring[0]
    b.tube(ring - A(0, 0.08, 0), 0.46, 7, 5.0, 0.10, cap=False)
    ring[:, 1] = ring[:, 1].min() - 0.06
    mid = ring[:-1].mean(0)
    m = len(ring) - 1
    k.add(np.vstack([ring[:-1] - A(0, 0.10, 0), mid - A(0, 0.16, 0)]), np.full((m + 1, 2), 0.5), np.tile(A(0, -1, 0), (m + 1, 1)), [[i, (i + 1) % m, m] for i in range(m)])
    blobs = crown(b, path[-1] - UP * 0.5, A(14, 14, 9), 17, 4.5, path, t, 0.60, 0.96, 0.95, 0.66, -0.15)
    canopy(l, blobs[:-1] + [(path[-1] + UP * 1.0, A(8, 8, 5))], 2.0, 0.66, 0.80, 0.6, 0.7)
    return {"Tronco": (b, "sumauma"), "Folhas": (l, "manduvi_f"), "Oco": (k, "oco")}


def acai():
    b, l, c = Geo(), Geo(), Geo()
    for i, (H, a, lean) in enumerate(((37, 0.3, 1.5), (32, 1.7, 4.5), (28, 2.9, 5.5), (34, 4.2, 4.0), (24, 5.4, 6.0))):
        h = A(math.cos(a), math.sin(a), 0)
        path = spline([h * 1.0 - UP, h * (1.2 + lean * 0.15) + UP * H * 0.35, h * (1.2 + lean * 0.5) + UP * H * 0.7, h * (1.2 + lean) + UP * H], 13)
        b.tube(path, np.interp(np.linspace(0, 1, 13), [0, 0.08, 1], [0.80, 0.52, 0.40]), 9, 4.0, 0.02)
        for j in range(5):                         # small roots at the base
            x = a + j * 1.26
            b.tube(spline([path[0] + UP * 2.2, path[0] + A(math.cos(x), math.sin(x), 0) * 0.8 + UP * 1.7, path[0] + A(math.cos(x), math.sin(x), 0) * 1.5], 4), 0.13, 4, 4)
        top = path[-1]
        n = max(7, int(10 * (0.5 + 0.5 * Q)))
        for j in range(n):
            k = j / (n - 1)
            frond(l, b, top + UP * (1.2 - 0.6 * k), a + j * 2.399963, 1.15 - 0.95 * k, rng.uniform(9.0, 11.0), 1.25 + 0.4 * k, 17, 3.3, 0.42, int(rng.integers(0, 6)), rng.uniform(-0.2, 0.2), 0.05, 0.10, n=6)
        for s in range(2):                         # purple bunches of acai
            x = a + 1.2 + s * 2.8
            hh = A(math.cos(x), math.sin(x), 0)
            o = top - UP * 0.9 + hh * 0.35
            for j in range(max(4, int(9 * Q))):
                w = unit(hh + 0.75 * A(*rng.normal(size=2), 0))
                L = rng.uniform(2.2, 3.4)
                c.tube(spline([o, o + w * 0.9 + UP * 0.1, o + w * 1.35 - UP * L * 0.55, o + w * 1.45 - UP * L], 5), np.array([0.11, 0.18, 0.27, 0.24, 0.13]), 5, 1.5, 0.12)
    return {"Tronco": (b, "anel"), "Folhas": (l, "palma"), "Acai": (c, "acai")}


def embauba():
    b, l = Geo(), Geo()
    path, t = trunk(b, [(0, 0, -1), (0.6, 0, 12), (-0.3, 0.4, 26), (0.5, 0.2, 41)], [1.15, 0.95, 0.85, 0.5], 12, 13, None, 7.0)
    for i in range(8):                             # stilt roots
        a = i * TAU / 8 + rng.uniform(-0.2, 0.2)
        h = A(math.cos(a), math.sin(a), 0)
        b.tube(spline([UP * rng.uniform(2.5, 4) + h * 0.5, h * 1.9 + UP * 1.8, h * 2.8 - UP], 5), np.linspace(0.36, 0.24, 5), 5, 6)
    ends = [(path[-1], unit(path[-1] - path[-2]))]
    for i in range(9):                             # few branches, bent like a candlestick
        k = 0.56 + 0.40 * i / 8
        o = at(path, t, k)
        a = i * 2.399963
        h = A(math.cos(a), math.sin(a), 0)
        L = 13.5 * (1.12 - 0.55 * i / 8)
        q = spline([o, o + h * L * 0.45 + UP * 0.8, o + h * L * 0.85 + UP * 3.4, o + h * L + UP * 6.5], 8)
        b.tube(q, np.linspace(0.46, 0.27, 8), 7, 7)
        ends.append((q[-1], unit(q[-1] - q[-2])))
        ends.append((q[4], unit(h * 0.3 + UP)))
    for p, d in ends:
        n = 10 if Q > 0.7 else 6
        for j in range(n):
            a = j * 2.399963
            z = 0.75 - 1.05 * j / n
            w = unit(A(math.cos(a), math.sin(a), 0) * math.sqrt(1 - z * z) + UP * z)
            e = p + w * rng.uniform(2.6, 3.8)
            b.tube([p, (p + e) / 2 + UP * 0.25, e], [0.12, 0.09, 0.07], 4, 5, cap=False)
            tuft(l, e, unit(UP + 0.65 * w), rng.uniform(2.3, 3.0) * (1.25 - 0.25 * Q), 0.45 + 0.4 * z + 0.25, unit(UP + 0.6 * w), 0.36, True)
    return {"Tronco": (b, "anel"), "Folhas": (l, "embauba_f")}


def candelabro():
    b, g, f = Geo(), Geo(), Geo()
    path, t = trunk(b, [(0, 0, -1), (0.2, 0, 4), (0, 0.2, 10)], [1.75, 1.4, 1.15], 13, 8, flare(5, 0.6, 1.4, 0.4, 1.6))
    o = path[-1]
    rib = lambda a, z: 1 + 0.26 * np.cos(5 * a)
    sd = 20 if Q > 0.7 else 18
    for i in range(27):                            # arms that go out and then up
        k = math.sqrt((i + 0.5) / 27)
        a = i * 2.399963
        h = A(math.cos(a), math.sin(a), 0)
        R = 11.5 * k * rng.uniform(0.93, 1.07)
        top = 30.5 - 7.5 * k ** 2 + rng.uniform(-1, 1)
        s = o - UP * (2.6 * k + 0.2)
        q = spline([s, s + h * R * 0.55 + UP * 1.2, s + h * R * 0.93 + UP * 4.6, A(h[0] * R, h[1] * R, 0) * 1.04 + UP * (o[2] + (top - o[2]) * 0.62), A(h[0] * R, h[1] * R, 0) * 1.08 + UP * top], 10 if Q > 0.7 else 7)
        n = len(q)
        rr = np.interp(np.linspace(0, 1, n), [0, 0.2, 0.9, 1], [0.60, 0.66, 0.60, 0.34]) * (1 + 0.07 * np.cos(np.arange(n) * 2.6))
        g.tube(q, rr, sd, 60.0, shape=rib)
        for j in range(2 if Q > 0.7 else 0):       # small red flowers on the tips
            x = j * 3.1 + i
            f.ball(q[-1] + A(math.cos(x) * 0.28, math.sin(x) * 0.28, 0.12), 0.26, (0, 0, 1, 1), 6, 5)
    out = {"Tronco": (b, "acacia"), "Bracos": (g, "cacto")}
    if f.n:
        out["Flores"] = (f, "florzinha")
    return out


def cavalinha():
    b, l, c = Geo(), Geo(), Geo()
    for x, y, H, R in ((0, 0, 50, 1.55), (5.0, -2.5, 31, 1.0), (-4.2, 3.2, 23, 0.8)):
        o = A(x, y, 0)
        dz = H / 15
        zs, rs = [-1.0], [R * 1.05]
        for i in range(1, 15):                     # stem made of pieces, each joint a little thicker
            q = R * (1 - 0.62 * (i / 15) ** 1.4)
            zs += [i * dz - 0.32, i * dz, i * dz + 0.32]
            rs += [q * 0.95, q * 1.22, q * 0.95]
        zs += [H - 0.2]
        rs += [R * 0.30]
        lean = lambda z: o + A(0.5 * math.sin(z * 0.06), 0.4 * math.sin(z * 0.08 + 1), z)
        b.tube([lean(z) for z in zs], rs, 14, 9.0)
        for i in range(4, 15):
            z = i * dz
            k = (i - 4) / 10
            p, q = lean(z), R * (1 - 0.62 * (i / 15) ** 1.4)
            L = (0.30 * H * (1 - 0.80 * k) * min(1, 0.55 + 1.6 * k)) * 0.80
            for ring, (m, up, size) in enumerate(((24, 0.55, 1.0), (15, 1.5, 0.72))):   # brush of long leaves
                for j in range(int(m * (0.4 + 0.6 * Q))):
                    a = j * TAU / int(m * (0.4 + 0.6 * Q)) + i * 0.7 + rng.uniform(-0.08, 0.08)
                    h = A(math.cos(a), math.sin(a), 0)
                    blade(l, p + h * q * 0.9, unit(h + UP * up), unit(UP - h * up), L * size * 1.75 * rng.uniform(0.85, 1.12), 0.60 * (1.6 - 0.6 * Q) * (0.7 + 0.3 * R), int(rng.integers(0, 6)), 0.75)
        t = lean(H - 0.3)
        c.tube([t, t + UP * 0.5 * R, t + UP * 1.6 * R, t + UP * 2.6 * R, t + UP * 3.2 * R], np.array([0.30, 0.62, 0.70, 0.45, 0.10]) * R, 10, 3.0)
    return {"Tronco": (b, "cavalinha"), "Folhas": (l, "feto"), "Cones": (c, "escama")}


TREES = {"coqueiro": coqueiro, "carvalho": carvalho, "ipe_pantanal": ipe, "sumauma_amazonia": sumauma, "acacia_savana": acacia, "baoba_savana": baoba, "samambaia_gigante": samambaia, "arvore_escama": escama,
         "amendoeira_praia": amendoeira, "mangue_praia": mangue, "araucaria": araucaria, "salgueiro": salgueiro, "caranda_pantanal": caranda, "manduvi_pantanal": manduvi, "acaizeiro_amazonia": acai, "embauba_amazonia": embauba,
         "candelabro_savana": candelabro, "cavalinha_gigante": cavalinha}
GREEN = ((0.30, 0.47, 0.12), (0.37, 0.55, 0.15), (0.26, 0.43, 0.14), (0.44, 0.60, 0.18))
PALM = [(0.27, 0.45, 0.11), (0.33, 0.52, 0.13), (0.24, 0.42, 0.13), (0.38, 0.56, 0.15), (0.30, 0.49, 0.16), (0.42, 0.58, 0.17), (0.66, 0.60, 0.20), (0.52, 0.37, 0.19)]
FERN = [(0.22, 0.44, 0.12), (0.28, 0.51, 0.14), (0.20, 0.40, 0.14), (0.34, 0.56, 0.16), (0.25, 0.48, 0.18), (0.38, 0.60, 0.18), (0.58, 0.58, 0.20), (0.42, 0.27, 0.14)]
REED = [(0.36, 0.50, 0.17), (0.42, 0.57, 0.20), (0.32, 0.47, 0.20), (0.47, 0.61, 0.22), (0.38, 0.54, 0.24), (0.52, 0.64, 0.25), (0.6, 0.6, 0.25), (0.45, 0.33, 0.18)]
LEAVES = {"carvalho_f": (GREEN, "largo", 1), "ipe_f": (((0.93, 0.36, 0.66), (0.97, 0.50, 0.75), (0.86, 0.27, 0.58), (1.0, 0.63, 0.82)), "flor", 2),
          "sumauma_f": (((0.20, 0.42, 0.13), (0.26, 0.50, 0.15), (0.17, 0.37, 0.15), (0.36, 0.57, 0.18)), "digit", 3),
          "acacia_f": (((0.42, 0.50, 0.15), (0.50, 0.57, 0.18), (0.36, 0.45, 0.14), (0.57, 0.62, 0.22)), "fino", 4),
          "amendoeira_f": (((0.34, 0.50, 0.14), (0.40, 0.56, 0.16), (0.28, 0.45, 0.14), (0.44, 0.58, 0.18), (0.62, 0.24, 0.10)), "largo", 6),
          "mangue_f": (((0.24, 0.42, 0.14), (0.30, 0.49, 0.16), (0.22, 0.38, 0.16), (0.42, 0.55, 0.20)), "largo", 7),
          "araucaria_f": (((0.22, 0.42, 0.17), (0.27, 0.48, 0.19), (0.19, 0.37, 0.17), (0.35, 0.54, 0.22)), "digit", 8),
          "salgueiro_f": (((0.42, 0.56, 0.20), (0.49, 0.62, 0.23), (0.37, 0.51, 0.20), (0.55, 0.65, 0.26)), "digit", 9),
          "manduvi_f": (((0.30, 0.46, 0.18), (0.37, 0.53, 0.20), (0.26, 0.41, 0.18), (0.45, 0.58, 0.23)), "digit", 10),
          "embauba_f": (((0.32, 0.50, 0.20), (0.39, 0.57, 0.23), (0.28, 0.45, 0.20), (0.47, 0.62, 0.28)), "largo", 11),
          "baoba_f": (((0.34, 0.50, 0.16), (0.42, 0.57, 0.18), (0.30, 0.45, 0.17), (0.50, 0.62, 0.21)), "digit", 5)}


def textures(folder):
    os.makedirs(folder, exist_ok=True)

    def need(n):
        return not os.path.exists(os.path.join(folder, n + ".png"))
    for k in ("coqueiro", "carvalho", "ipe", "sumauma", "acacia", "baoba", "samambaia", "escama", "anel", "cacto", "cavalinha"):
        if need(k + "_n") or need(k):
            c, h = paint.bark(k)
            paint.save(os.path.join(folder, k + ".png"), c)
            paint.save(os.path.join(folder, k + "_n.png"), paint.normal(h))
    for k, v in LEAVES.items():
        if need(k):
            paint.save(os.path.join(folder, k + ".png"), paint.foliage(*v))
    for k, p, f in (("palma", PALM, False), ("feto", FERN, True), ("junco", REED, False)):
        if need(k):
            paint.save(os.path.join(folder, k + ".png"), paint.blades(p, f))
    if need("coco"):
        n, h = paint.pn(9, 40, 6, 1.2), np.linspace(0, 1, paint.S)[:, None]
        img = np.concatenate([np.array(c)[None, None] * (0.75 + 0.5 * n[:, :256, None]) * (1.12 - 0.45 * h[..., None]) for c in ((0.42, 0.52, 0.16), (0.58, 0.48, 0.16), (0.45, 0.29, 0.15), (0.36, 0.48, 0.15))], 1)
        paint.save(os.path.join(folder, "coco.png"), img)
    for k, a, b in (("oco", (0.02, 0.012, 0.01), (0.05, 0.03, 0.02)), ("acai", (0.10, 0.04, 0.13), (0.33, 0.15, 0.38)), ("florzinha", (0.75, 0.10, 0.08), (0.98, 0.38, 0.16))):
        if need(k):
            paint.save(os.path.join(folder, k + ".png"), paint.ramp(paint.pn(11, 30, 30, 1.2, 256), (0.2, a), (0.8, b)))
    if need("palha"):
        n = paint.pn(10, 45, 9, 1.0)
        paint.save(os.path.join(folder, "palha.png"), paint.ramp(n, (0.2, (0.30, 0.20, 0.09)), (0.5, (0.62, 0.47, 0.23)), (0.85, (0.86, 0.72, 0.42))))


def material(name, folder):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    p = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")
    p.inputs["Roughness"].default_value = 1.0
    p.inputs["Specular IOR Level"].default_value = 0.1
    x = t.nodes.new("ShaderNodeTexImage")
    x.image = bpy.data.images.load(os.path.join(folder, name + ".png"))
    t.links.new(x.outputs[0], p.inputs["Base Color"])
    f = os.path.join(folder, name + "_n.png")
    if os.path.exists(f):
        x = t.nodes.new("ShaderNodeTexImage")
        x.image = bpy.data.images.load(f)
        x.image.colorspace_settings.name = "Non-Color"
        nm = t.nodes.new("ShaderNodeNormalMap")
        t.links.new(x.outputs[0], nm.inputs["Color"])
        t.links.new(nm.outputs[0], p.inputs["Normal"])
    m.use_backface_culling = True
    return m


def main():
    global Q, rng
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    tex = os.path.join(out, "textures")
    textures(tex)
    for i, (name, fn) in enumerate(TREES.items()):
        if a.only and name not in a.only:
            continue
        for q, sub in ((1.0, "modelos"), (0.3, "leves")):
            Q = q
            rng = np.random.default_rng(40 + i)
            bpy.ops.wm.read_factory_settings(use_empty=True)
            total = []
            for part, (g, mat) in fn().items():
                o = g.build(f"{name}_{part}", material(mat, tex))
                total.append((part, len(o.data.loop_triangles)))
            os.makedirs(os.path.join(out, sub), exist_ok=True)
            bpy.ops.export_scene.gltf(filepath=os.path.join(out, sub, name + ("_leve" if q < 1 else "") + ".glb"), export_format="GLB", export_image_format="JPEG", export_jpeg_quality=88, export_animations=False)
            print("TREE", name, sub, sum(x[1] for x in total), total, flush=True)


if __name__ == "__main__":
    main()
