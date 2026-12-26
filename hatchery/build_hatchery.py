"""
Magic hatchery ("chocadeira") for the bird game, with the hatching of the secret bird.

    pip install bpy
    python build_hatchery.py --out out --still 40 170 300         # test frames
    python build_hatchery.py --out out --frames 1 336             # PNG frames
    python finish_video.py out                                    # glow + mp4

Z is up, the front looks to -Y. The egg is about 1.3 units tall.
"""
import argparse
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector, noise as mnoise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "ice_net"))
import build_ice_net as base

FPS, END = 24, 336
BURST = 7.0                                   # seconds
EGG_Z = 2.42
rng = np.random.default_rng(12)
TAU = math.tau


def A(*v):
    return np.array(v, float)


def unit(v):
    v = np.asarray(v, float)
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)


def mix(a, b, t):
    return np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t


def ss(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def ramp(stops, t):
    p = [s[0] for s in stops]
    return np.array([np.interp(t, p, [s[1][i] for s in stops]) for i in range(3)])


def fb(p, s=1.0, o=4):
    return mnoise.fractal(Vector(p) * s, 1.0, 2.0, o)


# ------------------------------------------------------------------ meshes
class Geo:
    def __init__(self):
        self.v, self.f, self.uv, self.c, self.n = [], [], [], [], 0

    def grid(self, P, col, close=False, uv=None):
        """P[i, j, 3]; close wraps j. col is one colour or an array [i, j, 3]."""
        P = np.asarray(P, float)
        a, b = P.shape[:2]
        if uv is None:
            uv = np.stack(np.meshgrid(np.linspace(0, 1, a), np.linspace(0, 1, b), indexing="ij"), -1)
        i, j = np.meshgrid(np.arange(a - 1), np.arange(b if close else b - 1), indexing="ij")
        k = (j + 1) % b
        q = np.stack([i * b + j, i * b + k, (i + 1) * b + k, (i + 1) * b + j], -1).reshape(-1, 4) + self.n
        self.f += q.tolist()
        self.raw(P.reshape(-1, 3), [], np.broadcast_to(col, P.shape).reshape(-1, 3), uv.reshape(-1, 2))

    def raw(self, v, f, col, uv=None):
        v = np.asarray(v, float)
        self.f += [[x + self.n for x in q] for q in f]
        self.v.append(v)
        self.c.append(np.broadcast_to(col, v.shape))
        self.uv.append(np.zeros((len(v), 2)) if uv is None else uv)
        self.n += len(v)

    def tube(self, path, rad, col, sides=6, flat=1.0, bump=0.0, ref=None):
        path = np.asarray(path, float)
        rad = np.broadcast_to(rad, len(path))
        t = unit(np.gradient(path, axis=0))
        ref = ref if ref is not None else A(0, 0, 1) if abs(t[:, 2]).mean() < 0.8 else A(1, 0, 0)
        s = unit(np.cross(t, ref))
        u = np.cross(s, t)
        an = np.arange(sides) / sides * TAU
        r = rad[:, None] * (1 + bump * rng.uniform(-1, 1, (len(path), sides)))
        P = path[:, None] + (r * np.cos(an))[..., None] * s[:, None] + (r * flat * np.sin(an))[..., None] * u[:, None]
        n0 = self.n
        self.grid(P, col if np.ndim(col) < 3 else col, True)
        n1 = self.n
        self.f += [list(range(n0, n0 + sides))[::-1], list(range(n1 - sides, n1))]

    def lathe(self, prof, col, sides=64, wob=0.0):
        an = np.arange(sides) / sides * TAU
        P = np.array([[(r * math.cos(a), r * math.sin(a), z) for a in an] for r, z in prof])
        self.grid(P, col, True)

    def feather(self, o, d, n, ln, wd, c0, c1, bend=0.15, seg=9, curl=0.0, tip=None):
        """o root, d direction, n the side that shows, c0 -> c1 (-> tip) along the shaft."""
        d = unit(d)
        s = unit(np.cross(d, n))
        n = np.cross(s, d)
        t = np.linspace(0, 1, seg)
        w = wd * (np.sin(np.pi * np.clip(0.06 + 0.90 * t ** 0.85, 0, 1)) ** 0.55) * (0.72 + 0.28 * t)
        w[0], w[-1] = wd * 0.10, wd * 0.05
        v = np.linspace(-1, 1, 5)
        c = np.asarray(o) + (d * ln)[None] * t[:, None] - n * (bend * ln * t[:, None] ** 2) + s * (curl * ln * t[:, None] ** 2)
        jag = 1 + rng.uniform(-0.05, 0.05, (seg, 5))
        P = c[:, None] + s * (w[:, None] * v * jag)[..., None] - n * (0.22 * w[:, None] * np.abs(v) ** 1.5)[..., None]
        P = P + d * (np.abs(v)[None] * w[:, None] * 0.35)[..., None]
        stops = [(0, c0), (0.6, c1), (1, tip if tip is not None else c1)]
        col = np.stack([ramp(stops, x) for x in t])[:, None] * rng.uniform(0.92, 1.08)
        self.grid(P, np.broadcast_to(col, P.shape), uv=np.stack(np.meshgrid(t * ln * 6, v, indexing="ij"), -1))

    def build(self, name, mat, parent=None, smooth=True, solid=0.0, bevel=0.0):
        me = bpy.data.meshes.new(name)
        me.from_pydata(np.concatenate(self.v).tolist(), [], self.f)
        me.validate()
        loops = np.zeros(len(me.loops), np.int32)
        me.loops.foreach_get("vertex_index", loops)
        me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.concatenate(self.uv)[loops].astype(np.float32).ravel())
        c = np.concatenate(self.c)
        a = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
        a.data.foreach_set("color", np.c_[np.clip(c, 0, 1) ** 2.2, np.ones(len(c))].astype(np.float32).ravel())
        me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
        me.materials.append(mat)
        o = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(o)
        o.parent = parent
        if solid:
            m = o.modifiers.new("solid", "SOLIDIFY")
            m.thickness = solid
        if bevel:
            m = o.modifiers.new("bevel", "BEVEL")
            m.width, m.segments, m.limit_method = bevel, 2, "ANGLE"
        return o


def empty(name, loc=(0, 0, 0), parent=None):
    o = bpy.data.objects.new(name, None)
    o.empty_display_size = 0.1
    bpy.context.scene.collection.objects.link(o)
    o.location, o.parent = loc, parent
    return o


# --------------------------------------------------------------- materials
def col_attr(n):
    return n.new("Attribute", {"attribute_name": "Col"}).outputs["Color"]


def shade(n, a, fac, dark):
    """a multiplied by dark..1 according to fac."""
    m = n.new("Mix", {"data_type": "RGBA", "blend_type": "MULTIPLY"}, i0=1.0)
    n.t.links.new(a, m.inputs[6])
    g = n.new("CombineColor")
    v = n.rng(fac, 0.0, 1.0, dark, 1.0)
    for i in range(3):
        n.t.links.new(v, g.inputs[i])
    n.t.links.new(g.outputs[0], m.inputs[7])
    return m.outputs[2]


def blend(n, fac, a, b):
    m = n.new("Mix", {"data_type": "RGBA"}, i0=fac)
    for v, i in ((a, 6), (b, 7)):
        if isinstance(v, bpy.types.NodeSocket):
            n.t.links.new(v, m.inputs[i])
        else:
            m.inputs[i].default_value = (*v, 1)
    return m.outputs[2]


def m_wood(name, scale, moss=0.0):
    n = base.Nodes(name)
    co = n.coord(scale)
    big, fine = n.noise(co, 5, 7, 0.62, 0.8), n.noise(co, 24, 6, 0.65)
    h = n.math("ADD", n.math("MULTIPLY", big, 0.7), n.math("MULTIPLY", fine, 0.35))
    c = shade(n, col_attr(n), n.rng(h, 0.36, 0.66, 0, 1), 0.22)
    rough = 0.72
    if moss:
        k = n.math("ADD", n.math("MULTIPLY", n.up_facing(), 0.45), n.math("MULTIPLY", n.noise(n.coord(), 4.5, 6, 0.65), 0.9))
        k = n.rng(k, 0.66, 0.80, 0, moss)
        g = n.ramp(n.noise(n.coord(), 45, 4), [(0.3, (0.012, 0.045, 0.012)), (0.7, (0.10, 0.20, 0.04))])
        c = blend(n, k, c, g)
        rough = 0.85
    p = n.new("BsdfPrincipled", Base_Color=c, Roughness=rough, Normal=n.bump(h, 0.75, 0.035))
    return n.finish(p.outputs[0])


def m_stone(name="Stone"):
    n = base.Nodes(name)
    co = n.coord()
    a, b = n.noise(co, 3.2, 8, 0.66), n.noise(co, 26, 6, 0.7)
    h = n.math("ADD", n.math("MULTIPLY", a, 0.6), n.math("MULTIPLY", b, 0.35))
    c = shade(n, col_attr(n), n.rng(h, 0.34, 0.62, 0, 1), 0.35)
    k = n.math("ADD", n.math("MULTIPLY", n.up_facing(), 0.30), n.math("MULTIPLY", n.noise(co, 2.6, 7, 0.65), 1.0))
    c = blend(n, n.rng(k, 0.80, 0.93, 0, 0.9), c, n.ramp(n.noise(co, 50, 3), [(0.3, (0.012, 0.045, 0.015)), (0.7, (0.09, 0.19, 0.05))]))
    p = n.new("BsdfPrincipled", Base_Color=c, Roughness=0.78, Normal=n.bump(h, 0.8, 0.04))
    return n.finish(p.outputs[0])


def m_gold():
    n = base.Nodes("Gold")
    co = n.coord()
    w = n.noise(co, 9, 7, 0.65)
    c = n.ramp(w, [(0.30, (0.20, 0.075, 0.015)), (0.52, (0.86, 0.50, 0.13)), (0.75, (1.0, 0.72, 0.30))])
    p = n.new("BsdfPrincipled", Base_Color=c, Metallic=1.0, Roughness=n.rng(w, 0.3, 0.7, 0.48, 0.20), Normal=n.bump(n.noise(co, 34, 4), 0.22, 0.012))
    return n.finish(p.outputs[0])


def m_feather(name="Feather", glow=0.0):
    n = base.Nodes(name)
    uv = n.new("SeparateXYZ", Vector=n.new("UVMap", {"uv_map": "UVMap"}).outputs[0])
    u, v = uv.outputs[0], n.math("ABSOLUTE", uv.outputs[1])
    ph = n.new("Math", {"operation": "SUBTRACT"}, i0=u, i1=n.math("MULTIPLY", v, 0.45)).outputs[0]
    barb = n.new("Math", {"operation": "MULTIPLY_ADD"}, i0=n.new("Math", {"operation": "SINE"}, i0=n.new("Math", {"operation": "MULTIPLY"}, i0=ph, i1=62.0).outputs[0]).outputs[0], i1=0.5, i2=0.5).outputs[0]
    patch = n.noise(n.coord(), 9, 4)
    c = shade(n, col_attr(n), n.math("ADD", n.math("MULTIPLY", barb, 0.55), n.math("MULTIPLY", patch, 0.6)), 0.45)
    c = blend(n, n.rng(v, 0.04, 0.09, 0.45, 0), c, (0.80, 0.86, 0.95))
    face = n.new("LayerWeight", Blend=0.35).outputs["Facing"]
    c = blend(n, n.rng(face, 0.45, 1.0, 0, 0.45), c, (0.10, 0.75, 0.95))
    nr = n.bump(barb, 0.35, 0.006)
    p = n.new("BsdfPrincipled", Base_Color=c, Roughness=0.42, Normal=nr)
    n.set(p, "Sheen Weight", 0.35)
    if glow:
        n.set(p, "Emission Color", c)
        n.set(p, "Emission Strength", glow)
    tr = n.new("BsdfTranslucent", Color=c)
    return n.finish(n.mix_shader(0.28, p.outputs[0], tr.outputs[0]))


def m_crystal(scale=5.0, glow=1.0):
    n = base.Nodes("Crystal")
    co = n.coord()
    c = col_attr(n)
    v = n.noise(co, scale, 3, 0.45, 0.4)
    face = n.new("LayerWeight", Blend=0.4).outputs["Facing"]
    cc = blend(n, n.math("MULTIPLY", n.rng(face, 0.2, 1, 0, 1), 0.6), shade(n, c, n.rng(v, 0.35, 0.65, 0, 1), 0.35), (0.95, 0.98, 1.0))
    p = n.new("BsdfPrincipled", Base_Color=cc, Roughness=0.10, IOR=1.6, Normal=n.bump(v, 0.05, 0.02))
    n.set(p, "Coat Weight", 0.8)
    n.set(p, "Emission Color", c)
    n.set(p, "Emission Strength", n.rng(v, 0.35, 0.68, 0.15 * glow, 1.1 * glow))
    return n.finish(p.outputs[0])


def m_glow(name, colour, strength):
    n = base.Nodes(name)
    v = n.new("Value")
    v.name = "Power"
    v.outputs[0].default_value = strength
    c = col_attr(n) if colour is None else (*colour, 1)
    return n.finish(n.new("Emission", Color=c, Strength=v.outputs[0]).outputs[0])


def m_shell():
    """Enamel like shell outside, pale and lit by the light of the egg inside."""
    n = base.Nodes("Shell")
    co = n.coord()
    c = col_attr(n)
    cloud, speck = n.noise(co, 6, 6, 0.6, 0.8), n.new("TexVoronoi", Vector=co, Scale=30.0).outputs[0]
    c = shade(n, c, n.rng(cloud, 0.32, 0.62, 0, 1), 0.66)
    c = blend(n, n.math("MULTIPLY", n.rng(speck, 0.10, 0.17, 1, 0), n.rng(cloud, 0.45, 0.6, 0, 0.85)), c, (0.90, 0.66, 0.26))
    face = n.new("LayerWeight", Blend=0.30).outputs["Facing"]
    c = blend(n, n.rng(face, 0.3, 1.0, 0, 0.40), c, (0.75, 0.35, 1.0))
    p = n.new("BsdfPrincipled", Base_Color=c, Roughness=0.24, Normal=n.bump(n.noise(co, 60, 3), 0.10, 0.004))
    n.set(p, "Coat Weight", 1.0)
    n.set(p, "Coat Roughness", 0.06)
    n.set(p, "Emission Color", c)
    n.set(p, "Emission Strength", 0.30)
    return n.finish(p.outputs[0])


# --------------------------------------------------------------- hatchery
WOOD, BARK, TWIG = A(0.50, 0.33, 0.20), A(0.40, 0.26, 0.17), A(0.56, 0.38, 0.23)
INDIGO, BLUE, CYAN, PALE, PINK = A(0.13, 0.08, 0.70), A(0.05, 0.30, 0.98), A(0.08, 0.80, 1.0), A(0.93, 0.97, 1.0), A(1.0, 0.52, 0.86)
VIOLET, YELLOW, RED = A(0.52, 0.22, 0.88), A(1.0, 0.88, 0.28), A(1.0, 0.25, 0.36)


def crystal(g, o, d, ln, r, col, sides=6):
    d = unit(d)
    s = unit(np.cross(d, A(0.3, 0.2, 1) if abs(d[2]) < 0.9 else A(1, 0, 0)))
    u = np.cross(s, d)
    ph = rng.uniform(0, TAU)
    ring = [[np.asarray(o) + d * ln * t + (s * math.cos(ph + k / sides * TAU) + u * math.sin(ph + k / sides * TAU)) * r * w * (1 + 0.12 * math.sin(k * 2.3)) for k in range(sides)] for t, w in ((0, 0.75), (0.68, 1.0), (1.0, 0.04))]
    v = np.array(ring).reshape(-1, 3)
    f = [[i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k] for i in range(2) for k in range(sides)]
    g.raw(v, f + [list(range(sides))[::-1], list(range(2 * sides, 3 * sides))], col)


def stone_block(g, a0, a1, r0, r1, z0, z1, n=9):
    """Wedge of the ring, rounded and worn."""
    col = A(0.44, 0.48, 0.57) * rng.uniform(0.75, 1.1)
    off = rng.uniform(0, 50, 3)
    L = np.linspace(-1, 1, n)
    for ax in range(3):
        for sg in (-1, 1):
            P = np.zeros((n, n, 3))
            for i, p in enumerate(L):
                for j, q in enumerate(L):
                    c = np.zeros(3)
                    c[ax], c[(ax + 1) % 3], c[(ax + 2) % 3] = sg, (p if sg > 0 else -p), q
                    e = np.abs(c)
                    c = c * (1 - 0.075 * (np.sort(e)[1] ** 6 + np.sort(e)[0] ** 6))
                    a, r, z = mix(a0, a1, (c[0] + 1) / 2), mix(r0, r1, (c[1] + 1) / 2), mix(z0, z1, (c[2] + 1) / 2)
                    w = A(r * math.cos(a), r * math.sin(a), z)
                    P[i, j] = w * A(1 + 0.012 * fb(w + off, 3), 1 + 0.012 * fb(w + off + 9, 3), 1) + A(0, 0, 0.030 * fb(w + off, 2.6))
            g.grid(P[::-1], col)


RUNES = [[[(-.5, -1), (-.5, 1), (.5, .3), (-.5, -.2)]], [[(0, -1), (0, 1)], [(-.6, .4), (0, 1), (.6, .4)]], [[(-.6, -.9), (.6, .9)], [(-.6, .9), (.6, -.9)]],
         [[(0, -1), (0, .1)], [(-.7, 1), (0, .1), (.7, 1)], [(0, .1), (0, 1)]], [[(0, -1), (.6, 0), (0, 1), (-.6, 0), (0, -1)]], [[(-.5, -1), (-.5, 1)], [(.5, -1), (.5, 1)], [(-.5, .4), (.5, -.4)]]]


def build_base(mats, root):
    g, ru = Geo(), Geo()
    n = 12
    for k in range(n):
        a0, a1 = (k + 0.03) / n * TAU, (k + 0.97) / n * TAU
        h = rng.uniform(0.17, 0.23)
        stone_block(g, a0, a1, 1.10, rng.uniform(1.62, 1.75), -0.05, h)
        am, c = (a0 + a1) / 2, 1.38
        out, side = A(math.cos(am), math.sin(am), 0), A(-math.sin(am), math.cos(am), 0)
        for st in RUNES[k % len(RUNES)]:
            for p, q in zip(st[:-1], st[1:]):
                pts = [out * (c + 0.13 * y) - side * 0.13 * x + A(0, 0, h + 0.004) for x, y in np.linspace(p, q, 5)]
                ru.tube(pts, 0.013, A(0.35, 0.92, 1.0), 6, 1.6)
    for k in range(8):
        stone_block(g, k / 8 * TAU + 0.02, (k + 1) / 8 * TAU - 0.02, 0.25, 1.08, -0.05, rng.uniform(0.20, 0.24), 8)
    for _ in range(26):
        a, r = rng.uniform(0, TAU), rng.uniform(1.8, 2.7)
        s = rng.uniform(0.05, 0.15)
        stone_block(g, a, a + s * 1.2 / r * 1.5, r, r + s * 1.6, -0.05, s * 0.9, 5)
    g.build("Stones", mats["stone"], root)
    ru.build("Runes", mats["rune"], root)


ROOTS = [(k / 7 * TAU + d, s) for k, (d, s) in enumerate([(0.1, 1.0), (-0.12, 0.85), (0.15, 1.05), (0.0, 0.8), (0.12, 1.0), (-0.15, 0.9), (0.08, 1.05)])]


def trunk_r(a, z):
    r = 0.47 + 0.10 * ss(1.15, 1.62, z) + 0.26 * (1 - ss(0.1, 0.95, z)) ** 1.6
    lobe = sum(s * math.exp(-((math.remainder(a - k, TAU)) / 0.24) ** 2) for k, s in ROOTS)
    r += lobe * 0.17 * (1 - ss(0.2, 1.25, z))
    p = A(math.cos(a) * 3.2, math.sin(a) * 3.2, z * 0.8)
    ridge = 1 - abs(fb(p, 1.6, 5)) * 1.7
    return r + 0.055 * ridge + 0.03 * fb(p, 0.6, 2)


def build_trunk(mats, root):
    g = Geo()
    zs, m = np.linspace(0.12, 1.62, 56), 104
    P = np.array([[(trunk_r(j / m * TAU, z) * math.cos(j / m * TAU), trunk_r(j / m * TAU, z) * math.sin(j / m * TAU), z) for j in range(m)] for z in zs])
    g.grid(P, BARK, True)
    for a, s in ROOTS:                                         # roots that grip the stones
        d, sd = A(math.cos(a), math.sin(a), 0), A(-math.sin(a), math.cos(a), 0)
        w = rng.uniform(-0.25, 0.25)
        t = np.linspace(0, 1, 16)
        ln = 1.05 * s
        path = np.array([d * (0.42 + ln * x) + sd * (w * x * x + 0.05 * math.sin(x * 7 + a)) + A(0, 0, 0.62 * (1 - x) ** 2.2 + 0.25 - 0.16 * ss(0.75, 1, x)) for x in t])
        g.tube(path, 0.17 * (1 - t) ** 0.7 + 0.025, BARK * 1.05, 12, 1.05, 0.10)
    for a, z, ln, up in ((2.75, 1.02, 0.42, 0.5), (0.35, 0.86, 0.36, 0.6), (4.2, 0.72, 0.3, 0.5)):   # broken branches
        d = A(math.cos(a), math.sin(a), up)
        t = np.linspace(0, 1, 7)
        g.tube([A(math.cos(a), math.sin(a), 0) * 0.42 + A(0, 0, z) + d * ln * x + A(0, 0, 0.1 * x * x) for x in t], 0.085 - 0.045 * t, BARK * 1.1, 10, 1, 0.12)
    g.build("Trunk", mats["bark"], root)

    # Carved collar and gold bands
    c, gold, gem = Geo(), Geo(), Geo()
    c.lathe([(0.52, 1.52), (0.63, 1.53), (0.665, 1.56), (0.67, 1.66), (0.655, 1.70), (0.60, 1.72), (0.3, 1.71)], A(0.86, 0.79, 0.64), 72)
    c.build("Collar", mats["ivory"], root)
    for r, z in ((0.655, 1.535), (0.665, 1.705)):
        a = np.linspace(0, TAU, 97)
        gold.tube(np.c_[r * np.cos(a), r * np.sin(a), np.full(97, z)], 0.026, A(1, 1, 1), 10)
    for k in range(10):
        a = (k + 0.25) / 10 * TAU
        d, sd = A(math.cos(a), math.sin(a), 0), A(-math.sin(a), math.cos(a), 0)
        o = d * 0.672 + A(0, 0, 1.62)
        q = np.linspace(0, TAU, 25)
        gold.tube([o + (sd * math.cos(x) * 0.050 + A(0, 0, 1) * math.sin(x) * 0.062) for x in q], 0.011, A(1, 1, 1), 6)
        P = np.array([[o + d * 0.040 * math.cos(b) + (sd * 0.043 * math.cos(x) + A(0, 0, 0.055) * math.sin(x)) * math.sin(b) for x in np.arange(12) / 12 * TAU] for b in np.linspace(1.5, 0.05, 5)])
        gem.grid(P, [CYAN, VIOLET, YELLOW, RED, BLUE][k % 5], True)

    # Arms: gold vines that hold the warm stones over the egg, as an incubator does
    for sx in (-1, 1):
        t = np.linspace(0, 1, 46)
        ctrl = np.array([(0.62, 0.10, 1.60), (0.98, 0.26, 1.78), (1.20, 0.34, 2.35), (1.10, 0.30, 3.00), (0.74, 0.16, 3.42), (0.36, 0.02, 3.42), (0.30, -0.02, 3.24)]) * A(sx, 1, 1)
        p = spline(ctrl, t)
        gold.tube(p, 0.060 - 0.036 * t, A(1, 1, 1), 12, ref=A(0, 1, 0.02))
        ph = t * 26                                             # thin vine twisted around the arm
        tt = unit(np.gradient(p, axis=0))
        s1 = unit(np.cross(tt, A(0, 1, 0.01)))
        s2 = np.cross(tt, s1)
        gold.tube((p + (s1 * np.cos(ph)[:, None] + s2 * np.sin(ph)[:, None]) * (0.066 - 0.034 * t)[:, None])[:40], 0.013, A(1, 1, 1), 6, ref=A(0, 1, 0.02))
        for k in (12, 19, 26, 33):                              # leaves
            leaf_dir = unit(tt[k] * 0.6 + A(-sx * 0.9, -0.25, 0.1))
            gold.feather(p[k], leaf_dir, A(0, -1, 0.2), 0.17, 0.042, A(1, 1, 1), A(1, 1, 1), 0.25, 7)
        end = p[-1]
        for x in range(3):
            q = np.linspace(0, TAU, 15)
            c0 = end - A(0, 0, 0.035 + 0.045 * x)
            ax = A(1, 0, 0) if x % 2 else A(0, 1, 0)
            gold.tube([c0 + ax * 0.016 * math.cos(y) + A(0, 0, 0.030) * math.sin(y) for y in q], 0.006, A(1, 1, 1), 5)
        c1 = end - A(0, 0, 0.17)
        sun = Geo()
        crystal(sun, c1, A(0, 0, -1), 0.20, 0.060, A(1.0, 0.40, 0.05))
        crystal(sun, c1, A(0, 0, 1), 0.05, 0.045, A(1.0, 0.40, 0.05))
        sun.build(f"HeatStone{'L' if sx < 0 else 'R'}", mats["heat"], root, False)
        gold.lathe([(0.0, 0)], A(1, 1, 1), 4) if False else None
        # Fan of feathers behind the arm, as on the enchanting table
        w = Geo()
        for row, (n, ln, wd, dep, cs) in enumerate(((11, 0.92, 0.115, 0.10, (INDIGO, BLUE, CYAN)), (10, 0.60, 0.10, 0.04, (INDIGO, VIOLET, PINK)), (9, 0.34, 0.075, -0.01, (BLUE, CYAN, PALE)))):
            for i in range(n):
                x = i / (n - 1)
                k = int(mix(8, 34, x))
                ang = math.radians(mix(-12, 84, x) + rng.uniform(-2, 2))
                d = A(sx * math.cos(ang), 0.20, math.sin(ang))
                w.feather(p[k] + A(0, dep + 0.006 * (i % 2), 0), d, A(-0.1 * sx, -1, 0.15), ln * (0.72 + 0.34 * math.sin(math.pi * (0.25 + 0.6 * x))) * rng.uniform(0.95, 1.05), wd, *cs[:2], 0.10, 12, -sx * 0.10, cs[2])
        w.build(f"Wing{'L' if sx < 0 else 'R'}", mats["feather"], root)
    gold.build("Gold", mats["gold"], root)
    gem.build("Gems", mats["crystal"], root)

    cr = Geo()
    for a, r, z, col, s in ((3.75, 0.62, 0.95, YELLOW, 0.8), (5.55, 0.60, 1.12, RED, 0.8), (4.25, 1.00, 0.2, CYAN, 1.3), (5.35, 1.02, 0.2, VIOLET, 1.25), (3.3, 1.75, 0.0, BLUE, 1.8), (6.15, 1.78, 0.0, CYAN, 1.6), (1.2, 1.6, 0.0, VIOLET, 2.0), (2.0, 1.7, 0, CYAN, 1.9)):
        o = A(math.cos(a) * r, math.sin(a) * r, z)
        for i in range(6):
            tilt = unit(A(rng.normal(), rng.normal(), 0)) * rng.uniform(0.1, 0.75) * (i > 0)
            d = (A(math.cos(a), math.sin(a), 0.75) if z > 0.5 else A(math.cos(a) * 0.25, math.sin(a) * 0.25, 1)) + tilt
            crystal(cr, o + tilt * 0.06 * s, d, s * (0.30 if i == 0 else rng.uniform(0.10, 0.22)), s * (0.055 if i == 0 else rng.uniform(0.028, 0.042)), mix(col, PALE, rng.uniform(0, 0.25)))
    cr.build("Crystals", mats["crystal"], root, False)


def spline(q, t):
    q = np.asarray(q, float)
    q = np.vstack([2 * q[0] - q[1], q, 2 * q[-1] - q[-2]])
    out = []
    for x in np.asarray(t) * (len(q) - 3):
        i = min(int(x), len(q) - 4)
        s, (a, b, c, d) = x - i, q[i:i + 4]
        out.append(0.5 * (2 * b + (c - a) * s + (2 * a - 5 * b + 4 * c - d) * s * s + (3 * b - a - 3 * c + d) * s ** 3))
    return np.array(out)


def build_nest(mats, root):
    g, f, sh = Geo(), Geo(), Geo()
    R, r0, z0 = 0.60, 0.17, 1.86
    for i in range(235):
        ph = rng.uniform(-1.9, 2.7)
        a0, span = rng.uniform(0, TAU), rng.uniform(0.5, 1.15) * rng.choice([-1, 1])
        rr = r0 * rng.uniform(0.72, 1.12)
        dph, t = rng.uniform(-0.9, 0.9), np.linspace(0, 1, 7)
        wob = rng.uniform(-0.022, 0.022, (7, 3))
        path = np.array([(math.cos(a0 + span * x) * (R + rr * math.cos(ph + dph * x)), math.sin(a0 + span * x) * (R + rr * math.cos(ph + dph * x)), z0 + rr * 0.95 * math.sin(ph + dph * x)) for x in t]) + wob
        g.tube(path, rng.uniform(0.012, 0.025) * (1 - 0.45 * t), TWIG * rng.uniform(0.55, 1.25), 6, 1, 0.12)
    for i in range(46):                                        # loose ends
        a, d2 = rng.uniform(0, TAU), rng.uniform(-0.9, 0.9)
        o = A(math.cos(a) * 0.68, math.sin(a) * 0.68, z0 + rng.uniform(-0.1, 0.14))
        d = unit(A(math.cos(a + d2 * 1.3), math.sin(a + d2 * 1.3), rng.uniform(-0.1, 0.5)))
        t = np.linspace(0, 1, 5)
        g.tube(np.array([o + d * 0.30 * x for x in t]) + rng.uniform(-0.01, 0.01, (5, 3)), rng.uniform(0.008, 0.015) * (1 - 0.6 * t), TWIG * rng.uniform(0.6, 1.3), 5)
    P = np.array([[(r * math.cos(a), r * math.sin(a), 1.76 + 0.17 * (r / 0.56) ** 2.5) for a in np.arange(40) / 40 * TAU] for r in np.linspace(0.58, 0.02, 9)])
    g.grid(P, TWIG * 0.42, True)
    g.build("Nest", mats["twig"], root)
    for i in range(70):                                        # down lining
        a = rng.uniform(0, TAU)
        o = A(math.cos(a) * rng.uniform(0.44, 0.56), math.sin(a) * rng.uniform(0.44, 0.56), z0 + rng.uniform(0.02, 0.13))
        d = A(math.cos(a + rng.uniform(-1, 1)) * 0.8, math.sin(a + rng.uniform(-1, 1)) * 0.8, rng.uniform(0.2, 0.7))
        f.feather(o, d, A(-math.cos(a), -math.sin(a), 1), rng.uniform(0.11, 0.19), 0.034, PALE * 0.95, PALE, rng.uniform(0.1, 0.6), 6, rng.uniform(-0.3, 0.3))
    for a, ln, cs in ((4.0, 0.42, (INDIGO, BLUE, CYAN)), (5.25, 0.38, (INDIGO, VIOLET, PINK)), (4.75, 0.30, (BLUE, CYAN, PALE)), (3.3, 0.36, (INDIGO, VIOLET, PINK)), (0.1, 0.36, (INDIGO, BLUE, CYAN)), (1.4, 0.4, (BLUE, CYAN, PALE))):
        o = A(math.cos(a) * 0.70, math.sin(a) * 0.70, z0 + 0.10)
        f.feather(o, A(math.cos(a + 0.7), math.sin(a + 0.7), -0.25), A(math.cos(a), math.sin(a), 0.8), ln, 0.055, *cs[:2], 0.30, 10, 0.15, cs[2])
    f.build("NestFeathers", mats["feather"], root)
    for i in range(16):
        a = i / 16 * TAU + rng.uniform(-0.15, 0.15)
        o = A(math.cos(a) * 0.72, math.sin(a) * 0.72, z0 + rng.uniform(-0.08, 0.12))
        crystal(sh, o, A(math.cos(a), math.sin(a), rng.uniform(0.1, 0.9)), rng.uniform(0.10, 0.16), 0.024, [PALE, VIOLET, CYAN][i % 3], 5)
    sh.build("NestCrystals", mats["crystal"], root, False)


# -------------------------------------------------------------------- egg
def egg_point(d, k=1.0):
    d = unit(d)
    w = 0.475 * (1 - 0.17 * d[..., 2:3] - 0.05 * d[..., 2:3] ** 2)
    return np.concatenate([d[..., :2] * w, d[..., 2:3] * 0.665], -1) * k


def sphere_cells(n):
    """Voronoi cells on the sphere: seeds and the polygon of each."""
    i = np.arange(n) + 0.5
    z = 1 - 2 * i / n
    a = i * math.pi * (1 + 5 ** 0.5)
    s = unit(np.c_[np.sqrt(1 - z * z) * np.cos(a), np.sqrt(1 - z * z) * np.sin(a), z] + rng.normal(0, 0.17, (n, 3)))
    cells = []
    for k in range(n):
        u = unit(np.cross(s[k], A(0.31, 0.2, 0.93) if abs(s[k][2]) < 0.9 else A(1, 0, 0)))
        v = np.cross(s[k], u)
        poly = [A(x, y) * 1.6 for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for m in np.argsort(-(s @ s[k]))[1:24]:
            h = s[k] - s[m]
            c, w = float(h @ s[k]), A(h @ u, h @ v)            # keep points with c + w.p >= 0
            new = []
            for p, q in zip(poly, poly[1:] + poly[:1]):
                dp, dq = c + w @ p, c + w @ q
                if dp >= 0:
                    new.append(p)
                if dp * dq < 0:
                    new.append(p + (q - p) * dp / (dp - dq))
            poly = new
        cells.append(unit(s[k] + np.array(poly) @ np.stack([u, v])))
    return s, cells


def rough_edge(p, q):
    """Same broken line for both neighbours of an edge."""
    if tuple(np.round(p, 4)) > tuple(np.round(q, 4)):
        return rough_edge(q, p)[::-1]
    r = np.random.default_rng(int(abs(np.round(p + q, 3) @ A(7919, 104729, 1299709))) % 2 ** 31)
    m = max(3, int(np.linalg.norm(p - q) / 0.075))
    t = np.linspace(0, 1, m + 1)
    side = unit(np.cross(p, q))
    amp = r.uniform(-1, 1, m + 1) * 0.030
    amp[0] = amp[-1] = 0
    return unit(p + (q - p) * t[:, None] + side * amp[:, None])


def build_egg(mats, parent):
    seeds, cells = sphere_cells(60)
    shards = []
    special = {}
    order = np.argsort(np.abs(seeds @ unit(A(0.30, -1, 0.35)) - 0.92))
    special[int(order[0])] = YELLOW
    for d, c in ((A(-0.5, -1, -0.25), PINK), (A(-0.9, -0.5, 0.5), YELLOW), (A(0.8, 0.6, 0.3), PINK), (A(0.9, -0.6, -0.4), VIOLET), (A(-0.4, 0.9, 0.2), YELLOW)):
        special[int(np.argmax(seeds @ unit(d)))] = c
    for k, (s, poly) in enumerate(zip(seeds, cells)):
        edge = np.concatenate([rough_edge(p, q)[:-1] for p, q in zip(poly, np.roll(poly, -1, 0))])
        c = unit(poly.mean(0))
        if np.dot(np.cross(edge[0] - c, edge[1] - c), c) < 0:
            edge = edge[::-1]
        centre = egg_point(c[None])[0]
        E = egg_point(edge)
        plane = E.mean(0)
        nrm = unit(centre)
        top = centre * 0.985
        rings = []
        for r in (0.985, 0.90, 0.6, 0.3, 0.02):               # flat cut facet with a soft bevel
            curved = egg_point(unit(c * (1 - r) + edge * r))
            flat = mix(top, E, r)
            p = mix(curved, flat, 0.55)
            if r > 0.95:
                p = p * 0.988
            rings.append(p)
        inner = [egg_point(unit(c * (1 - r) + edge * r), 0.935) for r in (0.02, 0.5, 0.98)]
        P = np.array(rings[::-1] + inner[::-1])               # front, wall, inside
        base_c = special.get(k)
        if base_c is None:
            base_c = ramp([(0, A(0.05, 0.10, 0.62)), (0.35, A(0.07, 0.30, 0.95)), (0.7, A(0.12, 0.62, 1.0)), (1, A(0.35, 0.93, 1.0))], (c[2] + 1) / 2 + rng.uniform(-0.1, 0.1))
        col = np.zeros(P.shape)
        col[:5] = base_c
        col[4] = mix(base_c, PALE, 0.30)
        col[5:] = A(0.86, 0.93, 1.0)
        g = Geo()
        g.grid(P - centre, col, True)
        o = g.build(f"Shard{k:02d}", mats["shell"], parent)
        o.location = centre
        shards.append((o, centre, c))
    g = Geo()
    d = np.array([[(math.sin(b) * math.cos(a), math.sin(b) * math.sin(a), math.cos(b)) for a in np.arange(32) / 32 * TAU] for b in np.linspace(0.02, math.pi - 0.02, 20)])
    g.grid(egg_point(d, 0.90), PALE, True)
    return shards, g.build("EggLight", mats["core"], parent)


# ------------------------------------------------------------------- bird
def build_bird(mats):
    root = empty("Bird")
    g, sk, fe = Geo(), Geo(), Geo()
    sp = np.array([(0, 0.40, -0.36), (0, 0.24, -0.24), (0, 0.06, -0.06), (0, -0.08, 0.16), (0, -0.09, 0.38), (0, -0.10, 0.54), (0, -0.16, 0.68), (0, -0.27, 0.72), (0, -0.335, 0.705)])
    rad = [0.05, 0.165, 0.235, 0.235, 0.145, 0.105, 0.130, 0.085, 0.030]
    t = np.linspace(0, 1, 60)
    path, r = spline(sp, t), np.interp(t, np.linspace(0, 1, 9), rad)
    r = np.convolve(np.pad(r, 3, "edge"), np.ones(7) / 7, "valid")
    tan = unit(np.gradient(path, axis=0))
    back = unit(np.cross(A(1, 0, 0), tan))                     # points to the bird's back
    sgn = np.sign(back[30][1]) or 1
    back = back * sgn

    def col(i, a):
        f = -math.cos(a)                                       # 1 at the front, -1 at the back
        x = i / 59
        c = mix(INDIGO, BLUE, 0.35 + 0.3 * math.sin(x * 9))
        belly = ss(0.0, 0.55, f) * (1 - ss(0.40, 0.52, x))
        c = mix(c, mix(PALE, CYAN, ss(0.12, 0.36, x)), belly)
        neck = ss(0.40, 0.55, x) * (1 - ss(0.70, 0.80, x))
        c = mix(c, A(0.10, 0.08, 0.72), neck * 0.9)
        face = ss(0.80, 0.86, x) * ss(-0.35, 0.35, f + 0.2)
        return mix(c, mix(CYAN, PALE, 0.3), face)
    an = np.arange(28) / 28 * TAU
    P = np.array([[path[i] + r[i] * 0.93 * (A(1, 0, 0) * math.sin(a) + back[i] * math.cos(a)) for a in an] for i in range(60)])
    sk.grid(P, np.array([[col(i, a) * 0.85 for a in an] for i in range(60)]), True)
    sk.build("BirdSkin", mats["skin"], root)
    for i in list(range(56, 2, -1)):                            # plumage, from the head down
        x = i / 59
        sz = np.interp(x, [0, 0.3, 0.6, 0.8, 1], [0.17, 0.15, 0.085, 0.050, 0.034])
        n = max(9, int(TAU * r[i] / (sz * 0.40)))
        if i % 2 and x < 0.5:
            continue
        for k in range(n):
            a = (k + 0.5 * (i // 2 % 2) + rng.uniform(-0.15, 0.15)) / n * TAU
            nn = A(1, 0, 0) * math.sin(a) + back[i] * math.cos(a)
            if x > 0.88 and -math.cos(a) > 0.2:
                continue
            slope = (r[max(i - 4, 0)] - r[i]) / (np.linalg.norm(path[max(i - 4, 0)] - path[i]) + 1e-6)
            d = -tan[i] + nn * (np.clip(slope, -0.7, 0.9) + 0.10)
            c = col(i, a)
            g.feather(path[i] + nn * r[i] * 0.95, d, nn, sz * rng.uniform(0.9, 1.15), sz * 0.30, c * 0.8, c, 0.10, 5, rng.uniform(-0.1, 0.1), mix(c, PALE, 0.30))
    for k in range(9):                                         # crest
        s = (k - 4) / 4
        g.feather(path[50] + back[50] * 0.10 + A(0.05 * s, 0, 0.02), A(0.42 * s, 0.62 - 0.1 * abs(s), 1.0), A(0, -1, 0.3), 0.50 * (1 - 0.35 * abs(s)), 0.032, BLUE, CYAN, 0.35, 9, 0.1 * s, YELLOW)
    for k in range(11):                                        # tail fan
        s = (k - 5) / 5
        g.feather(path[1] + A(0.05 * s, 0.03 * abs(s), 0), A(0.75 * s, 0.42, -1.0), A(0, -1, -0.3), 0.95 - 0.28 * abs(s), 0.085, BLUE, mix(CYAN, PALE, 0.4), -0.10, 14, 0.10 * s, PINK)
    for s in (-1, 1):                                          # two long streamers
        g.feather(path[1] + A(0.03 * s, 0.04, 0), A(0.30 * s, 0.55, -1.0), A(0, -1, -0.3), 1.45, 0.050, VIOLET, CYAN, -0.12, 18, -0.16 * s, YELLOW)
    g.build("BirdPlumage", mats["feather"], root)

    # Beak, eyes and feet
    hp = path[56]
    P = []
    for x in np.linspace(0, 1, 9):
        c = A(0, -0.300 - 0.185 * x, 0.722 - 0.060 * x ** 2.2)
        w, h = 0.048 * (1 - x) ** 0.75 + 0.002, 0.044 * (1 - x) ** 0.7 + 0.002
        P.append([c + A(w * math.sin(a), 0, h * math.cos(a) * (1.0 if math.cos(a) > 0 else 0.75)) for a in np.arange(14) / 14 * TAU])
    fe.grid(P, np.array([[mix(A(1.0, 0.72, 0.22), A(0.35, 0.20, 0.10), ss(0.55, 1, i / 8))] * 14 for i in range(9)]), True)
    for s in (-1, 1):
        hip = A(0.10 * s, 0.10, -0.24)
        knee, foot = hip + A(0.02 * s, 0.02, -0.17), hip + A(0.03 * s, -0.03, -0.36)
        fe.tube(spline([hip, knee, foot], np.linspace(0, 1, 9)), [0.040, 0.034, 0.026, 0.022, 0.023, 0.019, 0.018, 0.019, 0.022], A(1.0, 0.74, 0.25), 8, 1, 0.06)
        for k in range(4):
            a = [-0.6, 0, 0.6, math.pi][k]
            d = A(math.sin(a), -math.cos(a), 0)
            q = [foot + d * 0.13 * x + A(0, 0, 0.02 * math.sin(x * math.pi) - 0.075 * x ** 2) for x in np.linspace(0, 1, 7)]
            fe.tube(q, [0.018, 0.016, 0.017, 0.013, 0.014, 0.010, 0.002], np.repeat(np.repeat(np.array([[A(1.0, 0.74, 0.25)]] * 5 + [[A(0.16, 0.10, 0.10)]] * 2), 6, 1), 1, 0), 6)
        ey, wh = Geo(), Geo()
        o, out = A(0.100 * s, -0.205, 0.735), unit(A(0.86 * s, -0.50, 0.06))
        u1 = unit(np.cross(out, A(0, 0, 1)))
        u2 = np.cross(u1, out)
        for geo, rr, dep, c in ((wh, 0.044, 0.018, A(1.0, 0.80, 0.30)), (ey, 0.034, 0.036, A(0.015, 0.012, 0.04))):
            geo.grid([[o + out * dep * math.cos(b) + (u1 * math.cos(a) + u2 * math.sin(a)) * rr * math.sin(b) for a in np.arange(20) / 20 * TAU] for b in np.linspace(0.02, 1.9, 9)], c, True)
        wh.build("EyeRing", mats["horn"], root)
        ey.build("Eye", mats["eye"], root)
    fe.build("BirdHorn", mats["horn"], root)

    # Wings: arm > forearm > hand, each with its own feathers
    joints = []
    for s in (-1, 1):
        arm = empty(f"Arm{s}", (0.15 * s, 0.03, 0.22), root)
        fore = empty(f"Fore{s}", (0.36 * s, 0, 0.03), arm)
        hand = empty(f"Hand{s}", (0.44 * s, 0, 0.02), fore)
        joints.append((s, arm, fore, hand))
        segs = {"arm": (arm, 0.36), "fore": (fore, 0.44), "hand": (hand, 0.34)}
        rows = [("hand", 10, (8, 74), (1.02, 0.86), 0.078, 0.030, (BLUE, mix(CYAN, PALE, 0.25), PINK)), ("fore", 10, (77, 92), (0.80, 0.66), 0.080, 0.032, (BLUE, mix(CYAN, PALE, 0.25), PINK)), ("arm", 6, (92, 104), (0.62, 0.48), 0.080, 0.034, (BLUE, CYAN, PALE)),
                ("hand", 9, (14, 72), (0.60, 0.50), 0.070, 0.010, (INDIGO, BLUE, CYAN)), ("fore", 10, (75, 90), (0.48, 0.42), 0.072, 0.012, (INDIGO, BLUE, CYAN)), ("arm", 7, (90, 102), (0.40, 0.36), 0.072, 0.014, (INDIGO, BLUE, CYAN)),
                ("hand", 9, (18, 70), (0.32, 0.27), 0.052, -0.008, (A(0.10, 0.06, 0.5), INDIGO, BLUE)), ("fore", 11, (72, 88), (0.27, 0.25), 0.054, -0.007, (A(0.10, 0.06, 0.5), INDIGO, BLUE)), ("arm", 9, (88, 100), (0.25, 0.23), 0.056, -0.006, (A(0.10, 0.06, 0.5), INDIGO, BLUE)),
                ("hand", 10, (20, 68), (0.16, 0.14), 0.036, -0.022, (INDIGO, BLUE, CYAN)), ("fore", 13, (68, 84), (0.15, 0.14), 0.036, -0.022, (INDIGO, BLUE, CYAN)), ("arm", 11, (84, 98), (0.15, 0.14), 0.036, -0.022, (INDIGO, BLUE, CYAN))]
        geo = {k: Geo() for k in segs}
        for nm, n, (a0, a1), (l0, l1), wd, dep, cs in rows:
            for face in ((1, -1) if dep < 0.02 else (1,)):
                for i in range(n):
                    x = i / (n - 1)                             # 0 at the outer end
                    an = math.radians(mix(a0, a1, x) + rng.uniform(-1.2, 1.2))
                    ln = mix(l0, l1, x) * (1 - 0.16 * (1 - x) ** 4 * (nm == "hand"))
                    pos = A(segs[nm][1] * (1 - x) * s, face * (dep + 0.0025 * i), 0.012)
                    geo[nm].feather(pos, A(math.cos(an) * s, 0.05 * face, -math.sin(an)), A(0, -face, 0.05), ln * rng.uniform(0.97, 1.03), wd, *cs[:2], -0.05 * face, 12 if ln > 0.4 else 7, 0.10 * s * (nm == "hand"), cs[2])
        for nm, (par, ln) in segs.items():
            tt = np.linspace(-0.04, 1.0, 8)
            geo[nm].tube([A(ln * x * s, 0, 0.02) for x in tt], np.interp(tt, [0, 0.5, 1], {"arm": (0.075, 0.055, 0.045), "fore": (0.045, 0.040, 0.034), "hand": (0.034, 0.026, 0.008)}[nm]), INDIGO, 10)
            geo[nm].build(f"Wing_{nm}{s}", mats["feather"], par)
    return root, joints


# ------------------------------------------------------------------ stage
def build_stage(mats):
    g = Geo()
    n = 150
    L = np.sign(np.linspace(-1, 1, n)) * np.abs(np.linspace(-1, 1, n)) ** 1.7 * 26
    P = np.array([[(x, y, -0.02 + min(1.0, max(0, math.hypot(x, y) - 1.7) / 2.5) * (0.22 * fb((x, y, 0), 0.55, 6) + 0.05 * fb((x, y, 5), 2.4, 4))) for y in L] for x in L])
    g.grid(P, A(0.20, 0.25, 0.36))
    g.build("Ground", mats["ground"])
    c = Geo()                                                  # crystals of the cave, far behind
    for i in range(30):
        x = rng.uniform(4.2, 13) * rng.choice([-1, 1])
        y = rng.uniform(3.5, 12)
        for k in range(4):
            crystal(c, A(x + rng.uniform(-0.6, 0.6), y + rng.uniform(-0.5, 0.5), -0.9), A(rng.normal(0, 0.35), rng.normal(0, 0.2), 1), rng.uniform(1.4, 3.5), rng.uniform(0.14, 0.38), mix(A(0.08, 0.55, 0.85), A(0.35, 0.20, 0.85), rng.uniform(0, 1) ** 2))
    c.build("CaveCrystals", mats["far"], None, False)

    # Aurora curtains
    for k, (y, z, h, ph) in enumerate(((13, 5.0, 6.5, 0.0), (15.5, 6.2, 8.0, 2.2), (18, 4.6, 9.0, 4.1))):
        a = Geo()
        x = np.linspace(-34, 34, 220)
        yy = y + 1.3 * np.sin(x * 0.45 + ph) + 0.5 * np.sin(x * 1.3 + ph * 2)
        zz = z + 0.8 * np.sin(x * 0.25 + ph)
        P = np.stack([np.stack([x, yy + 0.25 * v, zz + h * (v - 0.35)], -1) for v in np.linspace(0, 1, 12)])
        a.grid(P, PALE, uv=np.stack(np.meshgrid(np.linspace(0, 1, 12), np.linspace(0, 1, 220), indexing="ij"), -1))
        a.build(f"Aurora{k}", mats["aurora"])

    # Light rays behind the bird: a disc that looks to the camera
    r = Geo()
    r.raw([(math.cos(a) * 9, 0, math.sin(a) * 9) for a in np.arange(48) / 48 * TAU], [list(range(48))], PALE)
    rays = r.build("Rays", mats["rays"])
    rays.location = (0, 2.6, 3.4)

    w = bpy.data.worlds.new("Night")
    bpy.context.scene.world = w
    w.use_nodes = True
    t = w.node_tree
    t.nodes.clear()
    L_ = t.links.new
    tc, out, bg = t.nodes.new("ShaderNodeTexCoord"), t.nodes.new("ShaderNodeOutputWorld"), t.nodes.new("ShaderNodeBackground")
    sep, rp = t.nodes.new("ShaderNodeSeparateXYZ"), t.nodes.new("ShaderNodeValToRGB")
    L_(tc.outputs["Generated"], sep.inputs[0])
    L_(sep.outputs[2], rp.inputs[0])
    el = rp.color_ramp.elements
    el[0].color, el[1].position, el[1].color = (0.010, 0.040, 0.13, 1), 0.6, (0.002, 0.006, 0.035, 1)
    vo, lt = t.nodes.new("ShaderNodeTexVoronoi"), t.nodes.new("ShaderNodeMapRange")
    vo.inputs["Scale"].default_value = 70
    L_(tc.outputs["Generated"], vo.inputs["Vector"])
    L_(vo.outputs["Distance"], lt.inputs[0])
    for i, v in ((1, 0.03), (2, 0.085), (3, 5.0), (4, 0.0)):
        lt.inputs[i].default_value = v
    sc, pw = t.nodes.new("ShaderNodeSeparateColor"), t.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.inputs[1].default_value = 3.0
    L_(vo.outputs["Color"], sc.inputs[0])
    L_(sc.outputs[0], pw.inputs[0])
    mu, add = t.nodes.new("ShaderNodeMath"), t.nodes.new("ShaderNodeMix")
    mu.operation = "MULTIPLY"
    L_(lt.outputs[0], mu.inputs[0])
    L_(pw.outputs[0], mu.inputs[1])
    add.data_type, add.blend_type = "RGBA", "ADD"
    add.inputs[0].default_value = 1
    L_(rp.outputs[0], add.inputs[6])
    L_(mu.outputs[0], add.inputs[7])
    L_(add.outputs[2], bg.inputs[0])
    L_(bg.outputs[0], out.inputs[0])
    return rays


def light_card(name, colour_nodes):
    n = base.Nodes(name)
    v = n.new("Value")
    v.name = "Power"
    c, a = colour_nodes(n)
    e = n.new("Emission", Color=c, Strength=n.new("Math", {"operation": "MULTIPLY"}, i0=a, i1=v.outputs[0]).outputs[0])
    return n.finish(n.new("AddShader", i0=e.outputs[0], i1=n.new("BsdfTransparent").outputs[0]).outputs[0])


def aurora_nodes(n):
    uv = n.new("SeparateXYZ", Vector=n.new("UVMap", {"uv_map": "UVMap"}).outputs[0])
    sh = n.new("Value")
    sh.name = "Shift"
    p = n.new("CombineXYZ", X=n.new("Math", {"operation": "MULTIPLY"}, i0=uv.outputs[1], i1=18.0).outputs[0], Y=n.math("MULTIPLY", uv.outputs[0], 0.25), Z=sh.outputs[0]).outputs[0]
    band = n.rng(n.noise(p, 1.0, 3, 0.5), 0.36, 0.72, 0, 1)
    fine = n.rng(n.noise(p, 7.0, 3, 0.6), 0.30, 0.70, 0.35, 1)
    fall = n.math("MULTIPLY", n.rng(uv.outputs[0], 0.0, 0.10, 0, 1), n.math("POWER", n.rng(uv.outputs[0], 0.05, 1.0, 1, 0), 1.7))
    c = n.ramp(n.math("ADD", n.math("MULTIPLY", uv.outputs[0], 0.7), n.math("MULTIPLY", band, 0.25)), [(0.10, (0.05, 0.95, 0.62)), (0.32, (0.05, 0.62, 1.0)), (0.55, (0.45, 0.18, 1.0)), (0.80, (1.0, 0.25, 0.75))])
    return c, n.math("MULTIPLY", n.math("MULTIPLY", band, fine), fall)


def rays_nodes(n):
    o = n.new("SeparateXYZ", Vector=n.new("TexCoord").outputs["Object"])
    flat = n.new("CombineXYZ", X=o.outputs[0], Z=o.outputs[2]).outputs[0]
    ln = n.new("VectorMath", {"operation": "LENGTH"}, i0=flat).outputs[1]
    d = n.new("VectorMath", {"operation": "NORMALIZE"}, i0=flat).outputs[0]
    k = n.math("MULTIPLY", n.rng(n.noise(d, 5.5, 2, 0.5), 0.44, 0.64, 0, 1), n.math("POWER", n.rng(ln, 0.0, 8.5, 1, 0), 2.4))
    halo = n.math("MULTIPLY", 0.6, n.math("POWER", n.rng(ln, 0.0, 3.0, 1, 0), 3.0))
    c = n.ramp(n.rng(n.new("SeparateXYZ", Vector=d).outputs[0], -1, 1, 0, 1), [(0.0, (0.05, 0.62, 1.0)), (0.4, (0.25, 0.75, 1.0)), (0.6, (1.0, 0.45, 0.85)), (1.0, (0.40, 0.20, 1.0))])
    return c, n.new("Math", {"operation": "ADD"}, i0=k, i1=halo).outputs[0]


def simple(name, rough, metallic=0.0, coat=0.0, bump=0.0):
    n = base.Nodes(name)
    kw = {"Normal": n.bump(n.noise(n.coord(), 28, 5), bump, 0.012)} if bump else {}
    p = n.new("BsdfPrincipled", Base_Color=col_attr(n), Roughness=rough, Metallic=metallic, **kw)
    n.set(p, "Coat Weight", coat)
    return n.finish(p.outputs[0])


def materials():
    return {"bark": m_wood("Bark", (1, 1, 0.22), 0.95), "twig": m_wood("Twigs", (1, 1, 1)), "ivory": m_wood("CarvedWood", (0.6, 0.6, 2.5)), "stone": m_stone(), "ground": m_stone("Ground"),
            "gold": m_gold(), "feather": m_feather(glow=0.05), "crystal": m_crystal(), "far": m_crystal(0.8, 0.35), "shell": m_shell(), "rune": m_glow("RuneLight", (0.03, 0.50, 1.0), 1.8),
            "heat": m_crystal(9.0, 1.6), "core": m_glow("EggCore", (0.55, 0.88, 1.0), 0.0), "spark": m_glow("Spark", None, 9.0),
            "skin": simple("Skin", 0.6), "horn": simple("Horn", 0.32, coat=0.5, bump=0.3), "eye": simple("EyeGlass", 0.05, coat=1.0),
            "aurora": light_card("Aurora", aurora_nodes), "rays": light_card("Rays", rays_nodes)}


# -------------------------------------------------------------- animation
def key(idb, path, frames, values, index=None):
    """Whole curve at once, linear between frames."""
    if not idb.animation_data:
        idb.animation_data_create()
    ad = idb.animation_data
    if not ad.action:
        ad.action = bpy.data.actions.new(idb.name)
    values = np.asarray(values, float)
    cols = values.T if values.ndim == 2 else [values]
    for i, col in enumerate(cols):
        fc = ad.action.fcurve_ensure_for_datablock(idb, path, index=i if values.ndim == 2 else (index or 0))
        fc.keyframe_points.add(len(frames))
        fc.keyframe_points.foreach_set("co", np.c_[frames, col].astype(np.float32).ravel())
        fc.keyframe_points.foreach_set("interpolation", [1] * len(frames))
        fc.update()


def shake(t):
    """How strongly the egg trembles."""
    s = 0.55 * ss(2.0, 2.15, t) * (1 - ss(2.35, 2.75, t)) + 0.8 * ss(3.3, 3.45, t) * (1 - ss(3.75, 4.15, t)) + 1.0 * ss(4.7, 4.8, t) * (1 - ss(5.1, 5.4, t))
    return s + 1.25 * ss(5.6, 6.9, t) * (t < BURST)


def animate(mats, egg, shards, core, bird, joints, rays, cam, target, lights):
    F = np.arange(1, END + 1)
    T = (F - 1) / FPS
    sh = np.array([shake(t) for t in T])
    lift = 0.14 * ss(5.6, 6.9, T)
    breathe = 1 + 0.006 * np.sin(T * 3.0)
    key(egg, "location", F, np.c_[sh * 0.010 * np.sin(T * 47), sh * 0.008 * np.sin(T * 39 + 1), EGG_Z + lift + sh * 0.010 * np.abs(np.sin(T * 31))])
    key(egg, "rotation_euler", F, np.c_[sh * 0.050 * np.sin(T * 26 + 0.5), sh * 0.095 * np.sin(T * 23), 0.10 * np.sin(T * 0.5) + sh * 0.05 * np.sin(T * 29)])
    key(egg, "scale", F, np.repeat((breathe + 0.03 * ss(6.3, 7.0, T))[:, None], 3, 1))

    # Cracks open one by one from a first point, then the shell flies apart
    first = unit(A(0.25, -1, 0.45))
    r2 = np.random.default_rng(5)
    for o, c, d in shards:
        far = math.acos(np.clip(float(d @ first), -1, 1)) / math.pi
        far_w = r2.uniform(0.35, 1.3)
        t0 = 3.35 + far * 2.9 + r2.uniform(-0.15, 0.15)
        gap = far_w * (0.0055 * ss(t0, t0 + 0.12, T) + 0.005 * ss(4.75, 5.0, T) * (T > t0) + 0.028 * ss(5.7, 7.0, T) ** 2)
        gap = gap + 0.005 * shake(0) + 0.003 * sh * (T > t0) * np.sin(T * 40 + far * 20)
        tb = np.clip(T - BURST, 0, None)
        keep = d[2] < -0.45                                     # the bottom stays in the nest
        if keep:
            loc = c[None] + d[None] * gap[:, None] + A(d[0], d[1], 0)[None] * (0.10 * ss(0, 0.3, tb))[:, None] - A(0, 0, 0.16)[None] * ss(0, 0.4, tb)[:, None]
            ax, w = unit(A(-d[1], d[0], 0.01)), 0.55 * ss(0, 0.3, tb)
            scl = np.ones(len(T))
        else:
            v = unit(d + r2.normal(0, 0.25, 3)) * r2.uniform(3.0, 6.5) + A(0, 0, 1.4)
            dist = (1 - np.exp(-1.5 * tb)) / 1.5
            loc = c[None] + d[None] * gap[:, None] + v[None] * dist[:, None] - A(0, 0, 1.0)[None] * (tb ** 2)[:, None]
            ax, w = unit(r2.normal(size=3)), r2.uniform(3, 8) * dist * 1.6
            scl = 1 - ss(1.6, 3.0, tb)
        key(o, "location", F, loc)
        eul, prev = [], None
        for a in w:
            e = Matrix.Rotation(a, 3, Vector(ax)).to_euler("XYZ", prev) if prev else Matrix.Rotation(a, 3, Vector(ax)).to_euler()
            prev = e
            eul.append(tuple(e))
        key(o, "rotation_euler", F, eul)
        key(o, "scale", F, np.repeat(np.maximum(scl, 1e-4)[:, None], 3, 1))
    pulse = 0.75 + 0.25 * np.sin(T * 9)
    glow = 0.6 + 7 * ss(3.3, 4.2, T) * pulse + 10 * ss(4.7, 5.4, T) * pulse + 45 * ss(5.6, 7.0, T) ** 2
    key(core, "scale", F, np.repeat(np.where(T < BURST, 1.0, np.maximum(1 - ss(0, 0.25, T - BURST), 1e-4))[:, None], 3, 1))
    nt = mats["core"].node_tree
    key(nt, 'nodes["Power"].outputs[0].default_value', F, glow)
    key(lights["Egg"].data, "energy", F, 14 * ss(3.3, 4.2, T) * pulse + 40 * ss(4.7, 5.6, T) * pulse + 160 * ss(5.7, 7.0, T) ** 2 * (T < BURST) + 900 * np.exp(-3.2 * np.clip(T - BURST, 0, None)) * (T >= BURST) + 12 * ss(8.4, 9.4, T))

    # Reveal: backlit first, then the light comes to the front
    dim = 1 - 0.45 * ss(1.0, 5.0, T) - 0.47 * ss(6.6, 7.1, T) + 1.05 * ss(8.7, 9.9, T)
    for nm in ("Key", "Fill"):
        key(lights[nm].data, "energy", F, lights[nm].data.energy * dim)
    key(lights["Front"].data, "energy", F, 330 * ss(8.7, 10.0, T))
    key(lights["Rim"].data, "energy", F, lights["Rim"].data.energy * (1 + 1.6 * ss(7.0, 7.6, T)))
    key(mats["rays"].node_tree, 'nodes["Power"].outputs[0].default_value', F, 0.10 * ss(4.7, 7.0, T) + 2.3 * ss(7.0, 7.4, T) - 1.75 * ss(8.8, 10.4, T))
    key(rays, "rotation_euler", F, np.c_[0 * T, 0.10 * T, 0 * T])
    key(rays, "location", F, np.c_[0 * T, 0 * T + 2.6, 2.6 + 1.45 * ss(7.0, 8.5, T)])
    key(mats["aurora"].node_tree, 'nodes["Power"].outputs[0].default_value', F, 0.55 + 0.9 * ss(6.9, 8.0, T) + 0.4 * ss(8.6, 10, T))
    key(mats["aurora"].node_tree, 'nodes["Shift"].outputs[0].default_value', F, T * 0.10)

    # The bird rises wrapped in its wings and opens them
    tb = T - BURST
    grow = 0.02 + 0.98 * ss(-0.02, 0.9, tb) ** 0.8
    key(bird, "scale", F, np.repeat(np.where(tb < 0, 1e-4, grow)[:, None], 3, 1))
    w_ = 7.4
    flap_on = ss(1.15, 1.9, tb)
    ph = w_ * np.clip(tb - 1.5, 0, None)
    sf = np.sin(ph) * flap_on
    key(bird, "location", F, np.c_[0.05 * np.sin(tb * 1.1) * flap_on, -0.10 * ss(0, 2, tb), 2.55 + 1.40 * ss(0.0, 1.5, tb) + 0.07 * np.sin(ph + 2.0) * flap_on])
    key(bird, "rotation_euler", F, np.c_[-0.10 * ss(0.5, 1.4, tb) + 0.05 * np.sin(ph + 1.0) * flap_on, 0.03 * np.sin(tb * 0.9), (1 - ss(0, 1.3, tb)) * 1.6 + 0.42 * ss(1.5, 3.0, tb) + 0.10 * np.sin(tb * 0.8)])
    shut = 1 - ss(0.65, 1.45, tb)
    over = np.exp(-((tb - 1.45) / 0.22) ** 2) * 0.22               # the snap of the opening
    for s, arm, fore, hand in joints:
        up = (0.34 + over + 0.50 * sf) * (1 - shut) - 0.55 * shut
        key(arm, "rotation_euler", F, np.c_[0 * T + 0.18 * np.cos(ph) * flap_on, -s * up, -s * (1.25 * shut - 0.12 * (1 - shut) + 0.22 * np.cos(ph) * flap_on)])
        key(fore, "rotation_euler", F, np.c_[0 * T, -s * ((0.10 + 0.26 * np.sin(ph - 0.7) * flap_on) * (1 - shut)), -s * (0.95 * shut + 0.05)])
        key(hand, "rotation_euler", F, np.c_[0 * T, -s * ((0.02 + over + 0.42 * np.sin(ph - 1.35) * flap_on) * (1 - shut) - 0.5 * shut), -s * (0.75 * shut)])

    # Sparks: they rise around the egg, then burst and drift
    F2 = F[::2]
    T2 = T[::2]
    for i in range(110):
        c = [CYAN, PINK, VIOLET, PALE, YELLOW][i % 5]
        g = Geo()
        g.grid([[(math.sin(b) * math.cos(x), math.sin(b) * math.sin(x), math.cos(b)) for x in np.arange(10) / 10 * TAU] for b in np.linspace(0.05, 3.09, 7)], c, True)
        o = g.build(f"Spark{i:03d}", mats["spark"])
        size = r2.uniform(0.006, 0.020)
        a0, sp, rr, per, off = r2.uniform(0, TAU), r2.uniform(0.3, 0.9), r2.uniform(0.6, 1.3), r2.uniform(2.2, 4.0), r2.uniform(0, 4)
        u = ((T2 + off) / per) % 1
        a = a0 + sp * T2
        rise = np.c_[np.cos(a) * rr * (1 - 0.4 * u), np.sin(a) * rr * (1 - 0.4 * u), 1.2 + 2.6 * u]
        on = np.sin(np.pi * u) * ss(1.0 + (i % 40) / 10, 2.0 + (i % 40) / 10, T2)
        v = unit(r2.normal(size=3)) * r2.uniform(1.0, 7.0)
        tt = np.clip(T2 - BURST, 0, None)
        burst = A(0, 0, 2.6)[None] + v[None] * ((1 - np.exp(-2.2 * tt)) / 1.5)[:, None] + np.c_[0.25 * np.sin(tt * 0.9 + a0), 0 * tt, -0.10 * tt + 0.2 * np.sin(tt * 0.7 + off)]
        aft = T2 >= BURST
        tw = 0.65 + 0.35 * np.sin(T2 * r2.uniform(3, 8) + a0)
        key(o, "location", F2, np.where(aft[:, None], burst, rise))
        key(o, "scale", F2, np.repeat(np.maximum(size * np.where(aft, 1.3 * tw, on), 1e-5)[:, None], 3, 1))

    # Loose feathers that float down after the burst
    for i in range(12):
        g = Geo()
        cs = [(BLUE, CYAN, PALE), (VIOLET, PINK, PALE), (INDIGO, BLUE, CYAN)][i % 3]
        g.feather(A(-0.12, 0, 0), A(1, 0, 0), A(0, 0, 1), 0.26, 0.042, *cs[:2], 0.25, 10, 0.1, cs[2])
        o = g.build(f"LooseFeather{i:02d}", mats["feather"])
        a, rr = r2.uniform(0, TAU), r2.uniform(0.6, 2.2)
        tt = np.clip(T2 - BURST, 0, None)
        go = 1 - np.exp(-2.5 * tt)
        sw = r2.uniform(0, TAU)
        key(o, "location", F2, np.c_[math.cos(a) * rr * go + 0.18 * np.sin(tt * 1.7 + sw), math.sin(a) * rr * go * 0.8 - 0.3 * go, 2.6 + r2.uniform(0.9, 2.2) * go - 0.24 * tt])
        key(o, "rotation_euler", F2, np.c_[0.7 * np.sin(tt * 1.7 + sw + 1), 0.5 * np.sin(tt * 1.3 + sw), sw + 0.6 * tt])
        key(o, "scale", F2, np.repeat(np.maximum(ss(0.0, 0.25, tt), 1e-4)[:, None], 3, 1))

    # Camera: push in on the egg, jump back with the burst, slow turn around the bird
    kt = [0, 2.2, 5.2, 6.9, 7.35, 8.8, 11.0, 14]
    dist = np.array([11.6, 9.6, 5.4, 4.1, 7.6, 9.3, 8.8, 8.5])
    tz = [2.02, 2.06, 2.42, 2.52, 3.0, 3.80, 3.97, 4.0]
    az = [-24, -15, -4, 0, 2, 5, 14, 24]
    cz = [2.7, 2.7, 2.75, 2.75, 2.9, 2.9, 3.1, 3.3]

    def smooth(v):
        x = np.interp(T, kt, v)
        k = np.hanning(17)
        y = np.convolve(np.pad(x, 8, "edge"), k / k.sum(), "valid")
        return y
    D, Z, Az, Cz = smooth(dist), smooth(tz), np.radians(smooth(az)), smooth(cz)
    q = 0.006 * sh ** 2 + 0.055 * np.exp(-3.0 * np.clip(T - BURST, 0, None)) * (T >= BURST)
    key(cam, "location", F, np.c_[D * np.sin(Az) + q * np.sin(T * 61), -D * np.cos(Az), Cz + q * np.sin(T * 53 + 2)])
    key(target, "location", F, np.c_[q * np.sin(T * 47 + 1), 0 * T, Z + q * np.sin(T * 57)])


def build_scene(samples):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    base.setup_render(samples)
    sc = bpy.context.scene
    sc.view_settings.look = "AgX - Medium High Contrast"
    mats = materials()
    root = empty("Hatchery")
    build_base(mats, root)
    build_trunk(mats, root)
    build_nest(mats, root)
    egg = empty("Egg", (0, 0, EGG_Z))
    shards, core = build_egg(mats, egg)
    return sc, mats, root, egg, shards, core


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--still", nargs="*", type=int, default=[])
    ap.add_argument("--frames", nargs=2, type=int)
    ap.add_argument("--samples", type=int, default=20)
    ap.add_argument("--size", nargs=2, type=int, default=(1280, 720))
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--noblur", action="store_true")
    ap.add_argument("--scale", type=int, default=100)
    args = ap.parse_args()
    out = os.path.abspath(args.out)
    os.makedirs(os.path.join(out, "frames"), exist_ok=True)
    sc, mats, root, egg, shards, core = build_scene(args.samples)
    bird, joints = build_bird(mats)
    rays = build_stage(mats)
    lights = {}
    for nm, loc, tgt, size, power, c in (("Key", (-4.2, -4.6, 5.6), (0, 0, 2.0), 2.2, 480, (0.78, 0.88, 1.0)), ("Fill", (4.8, -3.6, 2.4), (0, 0, 1.6), 3.0, 170, (0.62, 0.55, 1.0)),
                                         ("Rim", (2.6, 3.6, 4.8), (0, 0, 2.4), 2.0, 420, (0.35, 0.80, 1.0)), ("Front", (-1.6, -5.2, 4.6), (0, 0, 3.9), 2.4, 0, (1.0, 0.95, 0.92))):
        d = bpy.data.lights.new(nm, "AREA")
        d.size, d.energy, d.color = size, power, c
        o = bpy.data.objects.new(nm, d)
        o.location = loc
        o.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        o.visible_camera = False
        sc.collection.objects.link(o)
        lights[nm] = o
    for nm, loc, power, c, r in (("Egg", (0, -0.10, 3.05), 0, (0.60, 0.90, 1.0), 0.3), ("WarmL", (-0.30, -0.12, 2.98), 9, (1, 0.45, 0.14), 0.07), ("WarmR", (0.30, -0.12, 2.98), 9, (1, 0.45, 0.14), 0.07)):
        d = bpy.data.lights.new(nm, "POINT")
        d.energy, d.color, d.shadow_soft_size = power, c, r
        o = bpy.data.objects.new(nm, d)
        o.location, o.visible_camera = loc, False
        sc.collection.objects.link(o)
        lights[nm] = o
    cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    sc.collection.objects.link(cam)
    cam.data.lens, sc.camera = 48, cam
    target = empty("CameraTarget")
    con = cam.constraints.new("TRACK_TO")
    con.target, con.track_axis, con.up_axis = target, "TRACK_NEGATIVE_Z", "UP_Y"
    animate(mats, egg, shards, core, bird, joints, rays, cam, target, lights)

    sc.frame_start, sc.frame_end, sc.render.fps = 1, END, FPS
    sc.render.resolution_x, sc.render.resolution_y = args.size
    sc.render.resolution_percentage = args.scale
    sc.render.use_motion_blur, sc.render.motion_blur_shutter = not args.noblur, 0.45
    if args.threads:
        sc.render.threads_mode, sc.render.threads = "FIXED", args.threads
    sc.world.cycles.sampling_method = "NONE"                  # faint glows need no light sampling
    for m in bpy.data.materials:
        m.cycles.emission_sampling = "NONE"
    cy = sc.cycles
    cy.denoising_prefilter, cy.denoising_quality = 'FAST', 'BALANCED'
    cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces, cy.transparent_max_bounces, cy.adaptive_threshold = 4, 2, 2, 8, 0.04
    tris = sum(len(p.vertices) - 2 for o in bpy.data.objects if o.type == "MESH" for p in o.data.polygons)
    print("triangles in the scene:", tris)
    sc.frame_set(1)
    if not args.frames:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "hatchery.blend"), compress=True)
    todo = args.still or (range(args.frames[0], args.frames[1] + 1) if args.frames else [])
    for f in todo:
        p = os.path.join(out, "frames", f"{'still' if args.still else 'f'}_{f:04d}.png")
        if not args.still and os.path.exists(p):
            continue
        sc.frame_set(f)
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        print("frame", f, flush=True)


if __name__ == "__main__":
    main()
