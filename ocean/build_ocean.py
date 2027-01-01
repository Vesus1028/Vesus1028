"""Corals, seaweed and low poly fish for the ocean of the bird game.

    python build_ocean.py --out out [--only coral_cerebro ...]

1 unit = 1 stud, Z up, base at z = 0. Fish look to -Y, with the centre of the body at the origin.
Fish parts that move (tail, side fins) are separate objects, with the origin where they turn.
"""
import argparse
import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "trees"))
import build_trees as T
import paint
from build_trees import A, Geo, TAU, UP, spline, unit
from paint import pn, ramp, sm

S = paint.S
ORANGE, PINK, PURPLE, YELLOW, TEAL, RED, GREEN, BLUE = range(8)
CORAL = [(1.0, 0.50, 0.22), (1.0, 0.42, 0.60), (0.62, 0.36, 0.86), (0.98, 0.78, 0.25), (0.20, 0.76, 0.72), (0.90, 0.20, 0.24), (0.48, 0.78, 0.30), (0.28, 0.50, 0.95)]
ALGA = [(0.20, 0.52, 0.20), (0.27, 0.60, 0.22), (0.17, 0.47, 0.25), (0.36, 0.65, 0.25), (0.34, 0.44, 0.12), (0.44, 0.50, 0.15), (0.60, 0.14, 0.22), (0.70, 0.20, 0.30)]


def R():
    return T.rng


# ---------------------------------------------------------------- textures
def textures(folder):
    os.makedirs(folder, exist_ok=True)
    f = lambda n: os.path.join(folder, n + ".png")
    if os.path.exists(f("rocha")):
        return
    y, x = np.mgrid[0:S, 0:S] / S
    # 8 columns of colour, dark at the base (bottom) and pale at the tip (top), with polyps
    u, v = (x * 64) % 1 - 0.5, (y * 64 + 0.5 * (np.floor(x * 64) % 2)) % 1 - 0.5
    d = np.hypot(u, v)
    dot, hole = np.exp(-(d / 0.26) ** 2), np.exp(-(d / 0.10) ** 2)
    t = 1 - y
    img, k = np.zeros((S, S, 3)), np.floor(x * 8).astype(int)
    img = np.array(CORAL)[k] * (0.62 + 0.40 * sm(0, 0.8, t) + 0.16 * dot - 0.22 * hole + 0.20 * (pn(2, 14, 14) - 0.5))[..., None]
    img = paint.lay(img, sm(0.78, 1.0, t) * 0.75, (1.0, 0.95, 0.86))
    paint.save(f("corais"), img)
    paint.save(f("corais_n"), paint.normal(0.5 * dot - 0.4 * hole, 1.6))
    # Brain coral: a maze, from noise with only one size of wave
    r = np.random.default_rng(5)
    kx, ky = np.fft.fftfreq(S, 1 / S)[None], np.fft.fftfreq(S, 1 / S)[:, None]
    w = np.hypot(kx, ky)
    m = r.normal(size=(S, S))
    for _ in range(45):                            # the lines grow until they become a maze
        m = np.fft.ifft2(np.fft.fft2(m) * np.exp(-((w - 20) / 5.0) ** 2)).real
        m = np.tanh(1.6 * m / m.std())
    h = np.clip(0.5 + 0.5 * m, 0, 1)
    paint.save(f("cerebro"), ramp(h + 0.10 * (pn(3, 50, 50, 1) - 0.5), (0.05, (0.50, 0.27, 0.42)), (0.45, (0.82, 0.46, 0.58)), (0.95, (1.0, 0.72, 0.70))))
    paint.save(f("cerebro_n"), paint.normal(h, 5))
    paint.save(f("alga"), paint.blades([tuple(np.array(c) / 1.15) for c in ALGA]))
    n, s = pn(7, 5, 5, 1.7), pn(8, 50, 50, 1.0)
    h = np.clip(0.65 * n + 0.35 * s - 0.35 * sm(0.8, 1, 1 - np.abs(pn(9, 5, 5, 1.7) - 0.5) * 4), 0, 1)
    c = ramp(h, (0.15, (0.20, 0.21, 0.25)), (0.5, (0.43, 0.42, 0.43)), (0.85, (0.66, 0.63, 0.58)))
    c = paint.lay(c, sm(0.56, 0.70, pn(10, 4, 4, 1.8)) * 0.65, (0.56, 0.30, 0.46))
    c = paint.lay(c, sm(0.58, 0.74, pn(11, 5, 5, 1.8)) * 0.65, (0.30, 0.47, 0.25))
    paint.save(f("rocha_n"), paint.normal(h, 5))
    g = np.zeros((S, S, 3))                        # flat colours of the fish and of the pearl
    for i, c2 in enumerate(PAL.values()):
        g[(i // 8) * 128:(i // 8 + 1) * 128, (i % 8) * 128:(i % 8 + 1) * 128] = c2
    paint.save(f("peixes"), g)
    paint.save(f("rocha"), c)


PAL = dict(laranja=(1.0, 0.46, 0.08), laranja2=(0.96, 0.34, 0.05), laranja3=(1.0, 0.60, 0.16), branco=(0.98, 0.97, 0.94), preto=(0.05, 0.05, 0.07), branco2=(0.86, 0.90, 0.95),
           azul=(0.10, 0.36, 0.95), azul2=(0.07, 0.26, 0.80), azul3=(0.20, 0.52, 1.0), marinho=(0.04, 0.06, 0.20), amarelo=(1.0, 0.82, 0.10), amarelo2=(0.96, 0.68, 0.06),
           ouro=(0.95, 0.72, 0.22), ouro2=(0.84, 0.56, 0.16), ouro3=(1.0, 0.83, 0.36), creme=(1.0, 0.95, 0.80), creme2=(0.94, 0.86, 0.68), marrom=(0.50, 0.29, 0.12), rosa=(1.0, 0.56, 0.50), perola=(1.0, 0.95, 0.97), estrela=(1, 0.5, 0.2))


def pal_uv(name):
    i = list(PAL).index(name)
    return ((i % 8 + 0.5) / 8, 1 - (i // 8 + 0.5) / 8)


# ------------------------------------------------------------------ pieces
def ctube(g, path, rad, col, sides=6, v0=0.0, v1=0.96, cap=True):
    """Tube that uses the colour column col, from v0 to v1 along its length."""
    i0 = len(g.uv)
    g.tube(path, rad, sides, 5.0, cap=cap)
    a = g.uv[i0]
    n = len(path)
    m = len(a) // n
    u = np.tile(np.linspace(0.06, 0.94, m), n)
    v = np.repeat(np.linspace(v0, v1, n), m)
    g.uv[i0] = np.c_[(col + u) / 8, v]
    if cap:
        g.uv[i0 + 1] = np.c_[np.full(len(g.uv[i0 + 1]), (col + 0.5) / 8), np.full(len(g.uv[i0 + 1]), min(v1 + 0.02, 0.99))]


def sheet(g, P, uv, up=0.6):
    """Thin surface with both sides."""
    a, b = P.shape[:2]
    n = unit(np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1)))
    f = [[i * b + j, (i + 1) * b + j, (i + 1) * b + j + 1, i * b + j + 1] for i in range(a - 1) for j in range(b - 1)]
    for s, q in ((1, f), (-1, [x[::-1] for x in f])):
        g.add(P + n * s * 0.008, uv, unit(n * s + UP * up), q)


def ribbon(g, p, d, L, w, col, bend, n=5, wave=0.0):
    """Soft leaf of seaweed, with both sides."""
    d = unit(d)
    t = np.linspace(0, 1, n + 1)
    a = R().uniform(0, TAU)
    s = A(math.cos(a), math.sin(a), 0)
    side = unit(np.cross(d, s))
    c = p + d * (L * t[:, None]) + bend * (t ** 2)[:, None] + s * (wave * np.sin(t * 7 + a))[:, None]
    ww = w * np.sin(np.pi * np.clip(0.16 + 0.80 * t, 0, 1)) ** 0.7
    P = np.stack([c - side * ww[:, None], c + side * ww[:, None]], 1)
    uv = np.stack([np.stack([np.full(n + 1, (col + 0.06) / 8), t * 0.97 + 0.01], -1), np.stack([np.full(n + 1, (col + 0.94) / 8), t * 0.97 + 0.01], -1)], 1)
    sheet(g, P, uv, 0.8)


def rock(g, c, r, flat=0.7, seed=None):
    i = len(g.uv)
    g.ball(c, (r, r * 0.9, r * flat), (0, 0, max(1, round(r * 0.8)), max(1, round(r * 0.5))), 13, 9, 0.55)


# ------------------------------------------------------------------ corals
def coral_cerebro():
    g = Geo()
    for c, r, hh in ((A(0, 0, 0), 2.9, 2.5), (A(3.0, -1.0, 0), 1.5, 1.35), (A(-2.5, -1.7, 0), 1.15, 1.0)):
        th, ph = np.linspace(0.03, 1.95, 12), np.linspace(0, TAU, 23)
        off = R().uniform(0, 9, 3)
        d = np.stack([np.sin(th)[:, None] * np.cos(ph), np.sin(th)[:, None] * np.sin(ph), np.cos(th)[:, None] * np.ones(23)], -1)
        k = 1 + 0.16 * np.array([[T.fb(q + off, 1.1) for q in row] for row in d])
        k[:, -1] = k[:, 0]
        P = c + d * A(r, r, hh) * k[..., None] + UP * 0.25
        uv = np.stack([th[:, None] * np.cos(ph), th[:, None] * np.sin(ph)], -1) * r * 0.16 + 0.5
        g.grid(P, uv, (c + UP * 0.2)[None, None])
    return {"Coral": (g, "cerebro")}


def coral_galho(col=ORANGE, n=10, H=1.9, depth=2):
    g = Geo()

    def grow(p, d, L, r, k, v):
        q = T.limb(p, d, L, 2, 0.14, 0.55)
        v1 = v + (0.97 - v) * (1 if k == 0 else 0.45)
        ctube(g, q, np.linspace(r, r * (0.72 if k else 0.45), len(q)), col, 5, v, v1)
        if k:
            dd = unit(q[-1] - q[0])
            for i in range(3 if k == depth else 2):
                s = unit(np.cross(dd, R().normal(size=3)))
                grow(q[-1] - dd * r * 0.4, unit(dd + s * R().uniform(0.5, 0.85) + UP * 0.25), L * R().uniform(0.62, 0.85), r * 0.72, k - 1, v1)
    for i in range(n):
        a = i * TAU / n * 1.0 + R().uniform(-0.2, 0.2)
        e = 0.85 + 1.5 * (i % 3) / 2
        grow(A(math.cos(a), math.sin(a), 0) * 0.7 - UP * 0.2, A(math.cos(a), math.sin(a), e), H * R().uniform(0.85, 1.15), 0.34, depth, 0.02)
    return {"Coral": (g, "corais")}


def coral_mesa():
    g = Geo()
    for (x, y, h, r, c) in ((0, 0, 3.0, 4.3, TEAL), (2.6, -2.2, 1.7, 2.6, TEAL), (-2.9, -1.4, 4.4, 2.5, TEAL)):
        o = A(x, y, 0)
        ctube(g, spline([o * 0.35 - UP * 0.2, o * 0.7 + UP * h * 0.5, o + UP * (h - 0.05)], 6), [0.95, 0.60, 0.46, 0.50, 0.75, 1.15], c, 9, 0.02, 0.4, False)
        ph = np.linspace(0, TAU, 29)
        ph0 = R().uniform(0, 6)
        rim = 1 + 0.10 * np.sin(3 * ph + ph0) + 0.05 * np.sin(7 * ph + 2 * ph0) + 0.03 * np.sin(14 * ph)
        prof = ((0.05, -0.05, 0.30), (0.55, 0.05, 0.35), (0.97, 0.42, 0.75), (1.0, 0.54, 0.97), (0.95, 0.60, 0.88), (0.6, 0.38, 0.55), (0.25, 0.28, 0.45), (0.01, 0.26, 0.42))
        P = np.array([[o + A(math.cos(a) * r * q * (1 + (w - 1) * q), math.sin(a) * r * q * (1 + (w - 1) * q), h + z * (0.6 + 0.13 * r) + 0.10 * q * math.sin(5 * a + ph0)) for a, w in zip(ph, rim)] for q, z, v in prof])
        uv = np.stack(np.broadcast_arrays((c + 0.06 + 0.88 * np.abs(((ph / TAU * 4) % 2) - 1))[None] / 8, np.array([p[2] for p in prof])[:, None]), -1)
        g.grid(P, uv, (o + UP * (h + 0.3))[None, None])
        for i in range(int(9 * r)):                # little fingers on the plate
            q = math.sqrt((i + 0.5) / (9 * r)) * 0.9
            a = i * 2.399963
            z = h + np.interp(q, [0, 0.25, 0.6, 0.95], [0.26, 0.28, 0.38, 0.60]) * (0.6 + 0.13 * r) - 0.05
            p = o + A(math.cos(a) * r * q, math.sin(a) * r * q, z)
            ctube(g, [p, p + UP * 0.22, p + A(*R().normal(0, 0.05, 2), R().uniform(0.34, 0.5))], [0.15, 0.13, 0.08], c, 5, 0.55, 0.96)
    return {"Coral": (g, "corais")}


def coral_leque():
    g = Geo()
    for o, sc, rot, col in ((A(0, 0, 0), 1.0, 0.1, PURPLE), (A(1.7, -1.2, 0), 0.6, -0.35, PURPLE)):
        cr, sr = math.cos(rot), math.sin(rot)

        def put(p):
            p = np.asarray(p) * sc
            y = 0.06 * p[:, 0] ** 2 - 0.02 * p[:, 1] ** 2
            return o + np.c_[p[:, 0] * cr - y * sr, p[:, 0] * sr + y * cr, p[:, 1]]

        def grow(x, z, a, L, r, k):
            a2 = a + R().uniform(-0.10, 0.10)
            p1 = (x + math.sin(a) * L * 0.5, z + math.cos(a) * L * 0.5)
            p2 = (p1[0] + math.sin(a2) * L * 0.5, p1[1] + math.cos(a2) * L * 0.5)
            v = 0.1 + 0.8 * (5 - k) / 5
            ctube(g, put([(x, z), p1, p2]), np.array([r, r * 0.9, r * 0.8]) * sc ** 0.5, col, 4, v, v + 0.07, k == 0)
            if k:
                w = 0.30 + 0.03 * k
                for s in (-1, 1):
                    grow(*p2, a2 + s * w * R().uniform(0.8, 1.15), L * 0.84, r * 0.74, k - 1)
        ctube(g, put([(0, -0.3), (0, 0.5), (0, 1.1)]), np.array([0.55, 0.32, 0.27]) * sc ** 0.5, col, 6, 0, 0.1, False)
        for a in (-0.95, -0.32, 0.32, 0.95):
            grow(0, 0.95, a, 1.35, 0.17, 4)
    return {"Coral": (g, "corais")}


def esponja_tubo():
    g = Geo()
    for i, (x, y, h, r) in enumerate(((0, 0, 5.0, 0.72), (1.25, 0.35, 3.9, 0.62), (-1.15, 0.5, 3.4, 0.60), (0.5, -1.15, 2.7, 0.56), (-0.75, -1.0, 2.0, 0.52), (1.75, -0.8, 1.7, 0.46), (-1.9, -0.3, 1.5, 0.44))):
        lean = A(x, y, 0) * 0.45
        ph = np.linspace(0, TAU, 13)
        prof = ((-0.3, 0.80, 0.02), (0.2 * h, 0.86, 0.2), (0.55 * h, 1.0, 0.5), (0.9 * h, 1.10, 0.8), (h, 1.16, 0.97), (h + 0.05, 1.0, 0.97), (h - 0.15, 0.80, 0.6), (0.62 * h, 0.66, 0.05), (0.60 * h, 0.02, 0.0))
        P = np.array([[A(x, y, 0) * 0.8 + lean * (max(z, 0) / h) ** 1.5 * 1.6 + A(math.cos(a) * r * q * (1 + 0.05 * math.sin(3 * a + z + i)), math.sin(a) * r * q, z) for a in ph] for z, q, v in prof])
        uv = np.stack(np.broadcast_arrays((YELLOW + 0.06 + 0.88 * ph / TAU)[None] / 8, np.array([p[2] for p in prof])[:, None]), -1)
        C = np.array([[A(x, y, 0) * 0.8 + lean * (max(z, 0) / h) ** 1.5 * 1.6 + UP * z] for z, q, v in prof])
        g.grid(P, uv, C)
    return {"Esponja": (g, "corais")}


def coral_alface():
    g = Geo()
    for i in range(9):
        a0 = i * 2.399963
        k = math.sqrt((i + 0.5) / 9)
        o = A(math.cos(a0), math.sin(a0), 0) * 1.3 * k - UP * 0.15
        t, s = np.linspace(0, 1, 5), np.linspace(-1, 1, 21)
        L, el = R().uniform(2.0, 2.7) * (1 - 0.15 * k), 1.35 - 0.95 * k
        h = A(math.cos(a0), math.sin(a0), 0)
        sd = A(-math.sin(a0), math.cos(a0), 0)
        d = h * math.cos(el) + UP * math.sin(el)
        nn = np.cross(sd, d)
        f = R().uniform(0, 6)
        P = np.array([[o + d * L * q * (1 - 0.22 * w * w) + sd * 1.5 * (0.18 + 0.82 * q) * w + nn * (0.20 * q ** 2 * math.sin(8 * w + f) + 0.5 * q * w * w - 0.4 * q * q) for w in s] for q in t])
        uv = np.stack(np.broadcast_arrays((GREEN + 0.08 + 0.84 * (s + 1) / 2)[None] / 8, (0.10 + 0.88 * t)[:, None]), -1)
        sheet(g, P, uv, 0.12)
    return {"Coral": (g, "corais")}


def anemona():
    g, h = Geo(), Geo()
    ctube(g, [A(0, 0, -0.3), A(0, 0, 0.5), A(0, 0, 1.3), A(0, 0, 1.55)], [1.55, 1.15, 1.35, 1.45], RED, 14, 0.05, 0.5)
    for i in range(52):
        k = math.sqrt((i + 0.5) / 52)
        a = i * 2.399963
        o = A(math.cos(a), math.sin(a), 0)
        L = R().uniform(1.6, 2.2)
        p = o * 1.3 * k + UP * (1.6 - 0.15 * k)
        q = spline([p, p + o * L * 0.35 * k + UP * L * 0.5, p + o * L * (0.15 + 0.75 * k) + UP * L * (0.95 - 0.45 * k) + A(*R().normal(0, 0.15, 2), 0)], 5)
        ctube(h, q, [0.17, 0.155, 0.13, 0.12, 0.17], PINK, 5, 0.15, 0.97)
    return {"Base": (g, "corais"), "Tentaculos": (h, "corais")}


# ------------------------------------------------------------------- algae
def alga_gigante():
    st, l = Geo(), Geo()
    for i in range(6):
        a = i * 2.399963
        o = A(math.cos(a), math.sin(a), 0) * R().uniform(0.5, 1.6)
        H = R().uniform(15, 25)
        f = R().uniform(0, 6)
        z = np.linspace(-0.3, H, 13)
        path = np.c_[o[0] + 0.9 * np.sin(z * 0.30 + f) * (z / H) + o[0] * z / H, o[1] + 0.9 * np.cos(z * 0.26 + f) * (z / H) + o[1] * z / H, z]
        ctube(st, path, np.linspace(0.15, 0.06, 13), 5, 5, 0.1, 0.9)
        t = np.linspace(0, 1, 13)
        for j in range(int(H * 1.25)):
            k = 0.10 + 0.90 * (j + 0.5) / int(H * 1.25)
            p = T.at(path, t, k)
            b = j * 2.6 + f
            d = A(math.cos(b), math.sin(b), 0.75)
            if j % 2 == 0:
                l.ball(p + unit(d) * 0.28, (0.17, 0.17, 0.24), (4.1 / 8, 0.3, 4.9 / 8, 0.8), 6, 5)
            ribbon(l, p + unit(d) * 0.25, d, R().uniform(3.2, 4.6) * (1.15 - 0.4 * k), 0.50, int(R().integers(4, 6)), UP * 0.9 + A(0.5, 0.2, 0), 4, 0.10)
    for i in range(9):                             # holdfast
        a = i * TAU / 9
        ctube(st, spline([UP * 0.8, A(math.cos(a) * 1.0, math.sin(a) * 1.0, 0.5), A(math.cos(a) * 1.9, math.sin(a) * 1.9, -0.2)], 5), 0.14, 5, 5, 0.1, 0.5)
    return {"Talos": (st, "alga"), "Folhas": (l, "alga")}


def alga_fita():
    l = Geo()
    for i in range(48):
        a = i * 2.399963
        k = math.sqrt((i + 0.5) / 48)
        o = A(math.cos(a), math.sin(a), 0)
        ribbon(l, o * 1.7 * k - UP * 0.2, o * 0.28 * k + UP, R().uniform(3.2, 6.6) * (1.1 - 0.35 * k), R().uniform(0.13, 0.20), int(R().integers(0, 4)), A(R().uniform(0.5, 1.7), R().uniform(-0.5, 0.5), -0.5) + o * 0.6, 5, 0.12)
    return {"Folhas": (l, "alga")}


def alga_vermelha():
    l = Geo()
    for i in range(20):
        a = i * 2.399963
        k = math.sqrt((i + 0.5) / 20)
        o = A(math.cos(a), math.sin(a), 0)
        d = unit(o * (0.15 + 0.85 * k) + UP * 1.1)
        L = R().uniform(1.8, 2.7)
        p = o * 0.5 * k - UP * 0.1
        ribbon(l, p, d, L, 0.26, 6, UP * 0.3, 4, 0.12)
        for j in range(4):                         # each leaf opens in others
            s = unit(np.cross(d, R().normal(size=3)))
            ribbon(l, p + d * L * (0.35 + 0.15 * j), unit(d + s * 0.9), L * 0.50, 0.24, 6 + (i + j) % 2, UP * 0.25, 3, 0.10)
    return {"Folhas": (l, "alga")}


# ------------------------------------------------------------------ extras
def estrela_do_mar():
    g = Geo()
    ph, rr = np.linspace(0, TAU, 41), np.array([1.0, 0.98, 0.85, 0.62, 0.36, 0.14, 0.01])
    q = (np.cos(5 * ph) * 0.5 + 0.5) ** 1.5
    edge = 0.52 + 1.15 * q
    P = np.array([[A(math.cos(a) * e * r, math.sin(a) * e * r, 0.46 * (1 - r ** 2.2) * (0.75 + 0.25 * (1 - r)) + 0.03 - (0.06 if i == 0 else 0)) for a, e in zip(ph, edge)] for i, r in enumerate(rr)])
    uv = np.stack(np.broadcast_arrays((ORANGE + 0.06 + 0.88 * np.abs(((ph / TAU * 10) % 2) - 1))[None] / 8, (0.72 - 0.55 * rr)[:, None]), -1)
    g.grid(P, uv, A(0, 0, -0.3)[None, None])
    for i in range(5):
        a = i * TAU / 5
        for j in range(5):
            r = 0.28 + 0.26 * j
            z = 0.46 * (1 - (r / 1.67) ** 2.2) * (0.75 + 0.25 * (1 - r / 1.67))
            g.ball(A(math.cos(a) * r, math.sin(a) * r, z + 0.02), 0.085 - 0.008 * j, ((YELLOW + 0.2) / 8, 0.85, (YELLOW + 0.8) / 8, 0.95), 6, 5)
    return {"Estrela": (g, "corais")}


def concha_perola():
    g, p = Geo(), Geo()
    for side, tilt in ((-1, 0.0), (1, 1.02)):      # two halves, the top one open
        a, t = np.linspace(-1.42, 1.42, 27), np.linspace(0.02, 1, 7)
        rib = 0.055 * np.cos(np.arange(27) * math.pi)
        Q = np.array([[A(math.sin(x) * 1.75 * r, -math.cos(x) * 1.55 * r - 0.0, side * (0.62 * math.sin(math.pi * min(r * 0.62 + 0.10, 1)) * (1 - 0.25 * abs(x / 1.42) ** 2) - 0.52 * r ** 3 + rb * r * 1.2)) for x, rb in zip(a, rib)] for r in t])
        c, s = math.cos(tilt), math.sin(tilt)
        Q = np.stack([Q[..., 0], Q[..., 1] * c + Q[..., 2] * s, -Q[..., 1] * s + Q[..., 2] * c], -1)
        Q = Q + A(0, 0.75, 0.55)
        n = unit(np.cross(np.gradient(Q, axis=0), np.gradient(Q, axis=1)))
        out = UP * side if side < 0 else A(0, s, c)
        if (n * out).sum() < 0:
            n = -n
        uv = np.stack(np.broadcast_arrays((PINK + 0.08 + 0.84 * (a + 1.42) / 2.84)[None] / 8, (0.15 + 0.80 * t)[:, None]), -1)
        uvi = np.stack(np.broadcast_arrays((PINK + 0.08 + 0.84 * (a + 1.42) / 2.84)[None] / 8, (0.90 + 0.07 * t)[:, None]), -1)
        f = [[i * 27 + j, (i + 1) * 27 + j, (i + 1) * 27 + j + 1, i * 27 + j + 1] for i in range(6) for j in range(26)]
        v = Q.reshape(-1, 3)
        if np.cross(v[f[80][1]] - v[f[80][0]], v[f[80][2]] - v[f[80][0]]) @ n.reshape(-1, 3)[f[80][0]] < 0:
            f = [x[::-1] for x in f]
        g.add(Q, uv, n, f)
        g.add(Q - n * 0.07, uvi, -n, [x[::-1] for x in f])
    u, w = pal_uv("perola")
    p.ball(A(0, -0.15, 0.62), 0.42, (u, w, u, w), 12, 9)
    return {"Concha": (g, "corais"), "Perola": (p, "peixes")}


def pedra_mar():
    g, l = Geo(), Geo()
    for c, r, f in ((A(0, 0, 0.9), 2.6, 0.72), (A(2.3, -0.9, 0.5), 1.5, 0.75), (A(-2.0, -1.1, 0.4), 1.2, 0.8)):
        rock(g, c, r, f)
    return {"Pedra": (g, "rocha")}


def merge(dst, parts, pos, rot=0.0, sc=1.0):
    c, s = math.cos(rot), math.sin(rot)
    M = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    for name, (g, mat) in parts.items():
        d = dst.setdefault(mat, Geo())
        for v, uv, n in zip(g.v, g.uv, g.nr):
            d.v.append(v @ M.T * sc + A(*pos))
            d.uv.append(uv)
            d.nr.append(n @ M.T)
        d.f += [[i + d.n for i in q] for q in g.f]
        d.n += g.n


def recife_pronto():
    """A small reef already put together."""
    dst = {}
    g = Geo()
    for c, r, f in ((A(0, 1, 0.8), 4.6, 0.62), (A(4.6, -0.6, 0.4), 2.8, 0.62), (A(-4.6, 0, 0.4), 3.0, 0.66), (A(0.5, -3.2, 0.1), 2.0, 0.6), (A(-1.6, 2.6, 2.6), 2.4, 0.7)):
        rock(g, c, r, f)
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    tree = BVHTree.FromPolygons(np.concatenate(g.v).tolist(), g.f)
    merge(dst, {"p": (g, "rocha")}, (0, 0, 0))
    for fn, x, y, rot, s in ((coral_mesa, 2.4, 1.8, 0.5, 0.62), (coral_leque, -3.1, 2.2, 0.2, 0.80), (coral_cerebro, -4.4, -0.9, 0, 0.55), (esponja_tubo, 4.9, 0.2, 1, 0.62), (anemona, 0.2, -1.2, 0, 0.60),
                             (coral_alface, 2.1, -2.3, 0, 0.55), (alga_vermelha, -1.9, -2.3, 0, 0.62), (lambda: coral_galho(RED, 7, 1.7, 1), -0.9, 3.0, 0, 0.85), (alga_fita, 6.6, -1.6, 0, 0.55), (alga_fita, -6.7, 0.9, 1, 0.65), (estrela_do_mar, 0.6, -4.2, 0.3, 0.45)):
        hit = tree.ray_cast(Vector((x, y, 20)), Vector((0, 0, -1)))[0]
        merge(dst, fn(), (x, y, max(hit.z if hit else 0, 0) - 0.12), rot, s)
    names = {"rocha": "Pedra", "corais": "Corais", "cerebro": "Cerebro", "alga": "Algas"}
    return {names[m]: (g, m) for m, g in dst.items()}


# -------------------------------------------------------------------- fish
class Low:
    """Flat faces, each one with a colour of the palette."""

    def __init__(self, origin=(0, 0, 0)):
        self.f, self.o = [], A(*origin)

    def face(self, pts, col, out=None):
        p = np.asarray(pts, float)
        n = np.cross(p[1] - p[0], p[2] - p[0])
        if np.linalg.norm(n) < 1e-9 and len(p) > 3:
            n = np.cross(p[2] - p[0], p[3] - p[0])
        if out is not None and n @ np.asarray(out) < 0:
            p, n = p[::-1], -n
        self.f.append((p, unit(n), col))

    def body(self, rings, col, sides=10):
        """rings: (y, top, bottom, width). col(i, j, normal) gives the colour."""
        an = (np.arange(sides) + 0.5) / sides * TAU
        P = []
        for y, a, b, w in rings:
            c, s = np.sin(an), np.cos(an)
            P.append([A(w * x, y, a * z if z > 0 else b * z) for x, z in zip(c, s)])
        for i in range(len(P) - 1):
            for j in range(sides):
                k = (j + 1) % sides
                q = [P[i][j], P[i][k], P[i + 1][k], P[i + 1][j]]
                m = np.mean(q, 0) - A(0, (rings[i][0] + rings[i + 1][0]) / 2, 0)
                self.face(q, col(i, j, unit(m)), m)
        for i, d in ((0, -1), (-1, 1)):
            self.face(P[i], col(0 if i == 0 else len(P) - 2, 0, A(0, d, 0)), A(0, d, 0))

    def fin(self, pts, c0, c1=None, thick=0.05, rim=None):
        """Thin piece with an edge: outline pts, thicker in the middle. The first point is the root."""
        p = np.asarray(pts, float)
        n = unit(np.cross(p[1] - p[0], p[len(p) // 2] - p[0]) + 1e-12)
        m = p[0] * 0.45 + p.mean(0) * 0.55
        for s in (1, -1):
            for i in range(len(p)):
                k = (i + 1) % len(p)
                self.face([p[i], p[k], m + n * thick * s], (rim if rim and i not in (0, len(p) - 1) else c0 if i % 2 or c1 is None else c1), n * s)

    def eye(self, c, r, white="branco", look=(0, -0.10, 0.03)):
        for s in (-1, 1):
            o, d = A(c[0] * s, c[1], c[2]), unit(A(s, -0.22, 0.08))
            u = unit(np.cross(d, UP))
            v = np.cross(u, d)
            for rr, dd, col, sh in ((r, 0.05, white, A(0, 0, 0)), (r * 0.62, 0.09, "preto", A(*look) * r * 2), (r * 0.20, 0.12, "branco", A(*look) * r * 2 + A(0, -0.20 * r, 0.25 * r))):
                ring = [o + sh + d * dd + (u * math.cos(t) + v * math.sin(t)) * rr for t in np.arange(8) / 8 * TAU]
                back = [o + sh - d * 0.10 + (u * math.cos(t) + v * math.sin(t)) * rr * 1.05 for t in np.arange(8) / 8 * TAU]
                self.face(ring, col, d)
                for i in range(8):
                    self.face([ring[i], ring[(i + 1) % 8], back[(i + 1) % 8], back[i]], col, (ring[i] + ring[(i + 1) % 8]) / 2 - o - sh)

    def build(self, name, mat):
        v, f, uv = [], [], []
        for p, n, c in self.f:
            f.append(list(range(len(v), len(v) + len(p))))
            v += (p - self.o).tolist()
            uv += [pal_uv(c)] * len(p)
        me = bpy.data.meshes.new(name)
        me.from_pydata(v, [], f)
        li = np.zeros(len(me.loops), np.int32)
        me.loops.foreach_get("vertex_index", li)
        me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.array(uv, np.float32)[li].ravel())
        me.materials.append(mat)
        me.calc_loop_triangles()
        o = bpy.data.objects.new(name, me)
        o.location = self.o
        bpy.context.scene.collection.objects.link(o)
        return o


def side_fins(y, x, z, pts, c0, c1, rim=None):
    out = {}
    for s, nm in ((1, "NadadeiraE"), (-1, "NadadeiraD")):
        g = Low((x * s, y, z))
        g.fin([A(x * s, y, z) + A(p[0] * s, p[1], p[2]) for p in pts], c0, c1, 0.035, rim)
        out[nm] = (g, "peixes")
    return out


def peixe_palhaco():
    b = Low()
    rings = [(-1.45, 0.10, 0.10, 0.09), (-1.30, 0.30, 0.26, 0.24), (-0.98, 0.54, 0.46, 0.38), (-0.70, 0.67, 0.58, 0.45), (-0.64, 0.69, 0.60, 0.46), (-0.38, 0.75, 0.66, 0.48), (-0.32, 0.76, 0.67, 0.48),
             (0.02, 0.74, 0.66, 0.44), (0.08, 0.73, 0.65, 0.43), (0.36, 0.62, 0.55, 0.36), (0.42, 0.60, 0.53, 0.35), (0.78, 0.38, 0.35, 0.22), (0.84, 0.35, 0.33, 0.20), (1.00, 0.29, 0.28, 0.15), (1.06, 0.28, 0.27, 0.13), (1.18, 0.27, 0.26, 0.10)]
    band = {3: "preto", 4: "branco", 5: "preto", 7: "preto", 8: "branco", 9: "preto", 11: "preto", 12: "branco", 13: "preto"}
    b.body(rings, lambda i, j, n: band.get(i) or ("laranja3" if n[2] > 0.55 else "laranja2" if n[2] < -0.45 else "laranja"))
    b.fin([(0, -0.45, 0.68), (0, -0.30, 1.12), (0, 0.00, 1.20), (0, 0.18, 0.92), (0, 0.40, 1.15), (0, 0.66, 1.02), (0, 0.72, 0.40)], "laranja", "laranja3", 0.05)
    b.fin([(0, 0.20, -0.55), (0, 0.30, -0.98), (0, 0.62, -0.92), (0, 0.74, -0.32)], "laranja", "laranja2", 0.05)
    for s in (-1, 1):
        b.fin([(0.15 * s, -0.42, -0.58), (0.30 * s, -0.22, -1.10), (0.26 * s, 0.05, -1.00), (0.14 * s, -0.05, -0.60)], "laranja", "laranja2", 0.04)
    b.eye((0.345, -1.04, 0.16), 0.155)
    t = Low((0, 1.12, 0))
    t.fin([(0, 1.10, 0), (0, 1.32, 0.42), (0, 1.72, 0.56), (0, 1.92, 0.34), (0, 1.96, 0), (0, 1.92, -0.34), (0, 1.72, -0.56), (0, 1.32, -0.42)], "laranja", "laranja3", 0.07, "preto")
    return {"Corpo": (b, "peixes"), "Cauda": (t, "peixes"), **side_fins(-0.55, 0.43, -0.12, [(0, 0, 0.12), (0.28, 0.30, 0.30), (0.46, 0.62, 0.10), (0.42, 0.66, -0.20), (0.18, 0.36, -0.28), (0, 0.02, -0.12)], "laranja", "laranja3", "preto")}


def peixe_cirurgiao():
    b = Low()
    rings = [(-1.95, 0.08, 0.14, 0.07), (-1.78, 0.24, 0.27, 0.17), (-1.50, 0.62, 0.55, 0.26), (-1.12, 0.96, 0.84, 0.33), (-0.62, 1.20, 1.06, 0.38), (-0.05, 1.27, 1.12, 0.38), (0.50, 1.14, 1.02, 0.33), (0.95, 0.82, 0.76, 0.25), (1.28, 0.44, 0.42, 0.16), (1.50, 0.24, 0.24, 0.11), (1.66, 0.23, 0.23, 0.08)]

    def col(i, j, n):
        z = n[2]
        if i >= 9:
            return "amarelo"
        if 3 <= i <= 7 and z > 0.60 and z < 0.99 or (i == 7 and abs(z) < 0.75) or (i == 2 and z > 0.82):
            return "marinho"
        if i in (4, 5) and -0.05 < z < 0.5 and False:
            return "marinho"
        return "azul3" if z > 0.5 else "azul2" if z < -0.5 else "azul"
    b.body(rings, col, 12)
    top = [(-1.20, 0.90), (-1.00, 1.36), (-0.45, 1.66), (0.20, 1.66), (0.80, 1.40), (1.18, 1.00), (1.20, 0.52), (0.40, 1.05), (-0.50, 1.10)]
    b.fin([(0, y, z) for y, z in top], "azul", "azul3", 0.05, "marinho")
    b.fin([(0, y, -z * 0.90) for y, z in ((-0.30, 1.10), (-0.05, 1.56), (0.50, 1.55), (1.00, 1.22), (1.20, 0.52), (0.50, 1.00))], "azul", "azul2", 0.05, "marinho")
    b.eye((0.235, -1.44, 0.20), 0.15)
    t = Low((0, 1.60, 0))
    t.fin([(0, 1.56, 0), (0, 1.85, 0.48), (0, 2.45, 1.02), (0, 2.28, 0.42), (0, 2.18, 0), (0, 2.28, -0.42), (0, 2.45, -1.02), (0, 1.85, -0.48)], "amarelo", "amarelo2", 0.07)
    return {"Corpo": (b, "peixes"), "Cauda": (t, "peixes"), **side_fins(-0.85, 0.33, -0.05, [(0, 0, 0.14), (0.26, 0.35, 0.38), (0.45, 0.80, 0.32), (0.34, 0.72, -0.05), (0, 0.04, -0.14)], "amarelo", "amarelo2")}


def baiacu():
    b = Low()
    rings = [(-1.42, 0.16, 0.18, 0.24), (-1.28, 0.44, 0.48, 0.56), (-0.98, 0.84, 0.92, 0.94), (-0.52, 1.10, 1.24, 1.20), (0.0, 1.16, 1.32, 1.26), (0.48, 1.00, 1.14, 1.08), (0.88, 0.68, 0.74, 0.74), (1.18, 0.38, 0.38, 0.38), (1.42, 0.24, 0.22, 0.17)]
    rg = np.random.default_rng(3)
    b.body(rings, lambda i, j, n: "creme" if n[2] < -0.30 else "creme2" if n[2] < -0.02 else ("marrom" if rg.uniform() < 0.16 and 1 < i < 6 else "ouro3" if n[2] > 0.72 else "ouro2" if rg.uniform() < 0.3 else "ouro"), 14)
    for i in range(62):                            # spikes
        z = 1 - 2 * (i + 0.5) / 62
        a = i * 2.399963
        d = A(math.sqrt(1 - z * z) * math.cos(a), math.sqrt(1 - z * z) * math.sin(a), z)
        if abs(d[1]) > 0.80 or (abs(d[0]) > 0.6 and d[1] < -0.35 and -0.3 < d[2] < 0.55) or (abs(d[0]) > 0.85 and abs(d[1]) < 0.4 and abs(d[2]) < 0.35):
            continue
        y = d[1] * 1.42
        up, dn, w = (np.interp(y, [r[0] for r in rings], [r[k] for r in rings]) for k in (1, 2, 3))
        k = math.hypot(d[0], d[2])
        p = A(d[0] / k * w, y, d[2] / k * (up if d[2] > 0 else dn)) * A(0.95, 1, 0.95)
        n = unit(A(p[0] / w ** 2, 0.55 * d[1], p[2] / (up if d[2] > 0 else dn) ** 2) + A(0, 0.25, 0))
        s = unit(np.cross(n, A(0.3, 1, 0.2)))
        u = np.cross(n, s)
        ring = [p + (s * math.cos(t) + u * math.sin(t)) * 0.085 for t in np.arange(4) / 4 * TAU]
        for j in range(4):
            q = (ring[j] + ring[(j + 1) % 4]) / 2 - p
            b.face([ring[j], ring[(j + 1) % 4], p + n * 0.36], "branco" if j % 2 else "creme", q)
    b.body([(-1.60, 0.10, 0.10, 0.17), (-1.55, 0.19, 0.20, 0.27), (-1.40, 0.20, 0.21, 0.29)], lambda i, j, n: "rosa", 8)
    b.face([A(0.12 * math.cos(t), -1.615, 0.055 * math.sin(t)) for t in np.arange(8) / 8 * TAU], "marrom", A(0, -1, 0))
    b.eye((0.80, -0.98, 0.40), 0.27)
    b.fin([(0, 0.52, 0.90), (0, 0.66, 1.36), (0, 0.98, 1.42), (0, 1.14, 1.08), (0, 1.02, 0.46)], "ouro", "ouro3", 0.06, "ouro2")
    b.fin([(0, 0.66, -0.90), (0, 0.80, -1.22), (0, 1.08, -1.14), (0, 1.06, -0.46)], "ouro", "ouro3", 0.06, "ouro2")
    t = Low((0, 1.38, 0))
    t.fin([(0, 1.34, 0), (0, 1.56, 0.34), (0, 1.98, 0.50), (0, 2.08, 0.18), (0, 2.08, -0.18), (0, 1.98, -0.50), (0, 1.56, -0.34)], "ouro", "ouro3", 0.07, "ouro2")
    return {"Corpo": (b, "peixes"), "Cauda": (t, "peixes"), **side_fins(-0.10, 1.20, -0.02, [(0, 0, 0.18), (0.34, 0.18, 0.36), (0.60, 0.42, 0.20), (0.62, 0.46, -0.14), (0.36, 0.26, -0.32), (0, 0.04, -0.18)], "ouro", "ouro3", "ouro2")}


ITEMS = {"corais": (coral_cerebro, coral_galho, coral_mesa, coral_leque, coral_alface, esponja_tubo, anemona), "algas": (alga_gigante, alga_fita, alga_vermelha),
         "enfeites": (estrela_do_mar, concha_perola, pedra_mar, recife_pronto), "peixes": (peixe_palhaco, peixe_cirurgiao, baiacu)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    tex = os.path.join(out, "textures")
    textures(tex)
    T.Q = 1.0
    i = 0
    for kind, fns in ITEMS.items():
        for fn in fns:
            i += 1
            n = fn.__name__
            if a.only and n not in a.only:
                continue
            T.rng = np.random.default_rng(70 + i)
            bpy.ops.wm.read_factory_settings(use_empty=True)
            tri = []
            for part, (g, mat) in fn().items():
                o = g.build(f"{n}_{part}", T.material(mat, tex))
                tri.append((part, len(o.data.loop_triangles)))
            os.makedirs(os.path.join(out, "modelos", kind), exist_ok=True)
            bpy.ops.export_scene.gltf(filepath=os.path.join(out, "modelos", kind, n + ".glb"), export_format="GLB", export_image_format="JPEG", export_jpeg_quality=90, export_animations=False)
            d = [v for o in bpy.data.objects for v in [(o.matrix_basis @ x.co) for x in o.data.vertices]]
            d = np.array(d)
            print("SEA", kind, n, sum(x[1] for x in tri), tri, "size", np.round(d.max(0) - d.min(0), 1), flush=True)


if __name__ == "__main__":
    main()
