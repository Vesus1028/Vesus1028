"""Bird glider for the player, with the wind moving the cloth.

    python build_glider.py --out out --still 40 130 220
    python build_glider.py --out out --frames 1 264
    python build_glider.py --out out --game              # glider_game.glb for Roblox

Front looks to -Y, Z up. Two studs per unit. The handle is the origin of the player's hands.
"""
import argparse
import math
import os
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "hatchery"))
import build_hatchery as h
from build_hatchery import A, Geo, INDIGO, BLUE, CYAN, PALE, PINK, VIOLET, YELLOW, RED, TAU, empty, key, mix, ss, unit

FPS, END = 24, 264
SPAN, CHORD, BAR = 3.1, 1.75, -1.32
RIBS = (0.0, 0.20, 0.42, 0.64, 0.84, 1.0)
rng = h.rng
W1, W2 = 5.2, 11.5                                # speed of the two waves of the wind


# ------------------------------------------------------------------ shape
def lead(a):                                      # leading edge, a = 0 centre .. 1 tip
    return -1.05 + 0.55 * a + 1.05 * a ** 2.6


def chord(a):
    return CHORD * (1 - 0.62 * a ** 1.9)


def height(a):
    return 0.42 * np.sin(np.pi * 0.62 * a) - 0.22 * a ** 3


def wing(a, v, s, off=0.0):
    a, v = np.asarray(a, float), np.asarray(v, float)
    k = np.clip(np.searchsorted(RIBS, a, "right") - 1, 0, len(RIBS) - 2)
    r = np.array(RIBS)
    bay = (a - r[k]) / (r[k + 1] - r[k])
    puff = np.sin(np.pi * bay)
    c = chord(a) * (1 - 0.085 * puff)              # scalloped back edge
    z = height(a) + 0.17 * np.sin(np.pi * v ** 0.75) * (1 - 0.45 * a) + 0.075 * puff * np.sin(np.pi * v ** 0.8) + off
    return np.stack([s * SPAN * a, lead(a) + c * v, z], -1)


def wind(p):
    """Displacement of a point for the four parts of the wave (sin, cos of two waves)."""
    x, y = p[:, 0], p[:, 1]
    a = np.clip(np.abs(x) / SPAN, 0, 1.15)
    q = np.clip((y - lead(np.minimum(a, 1))) / CHORD, 0, 2.6)
    f1, f2 = 2.5 * y + 1.1 * np.abs(x), 5.5 * y - 2.6 * x
    w1, w2 = 0.088 * q ** 1.6, 0.026 * q ** 1.3
    out = []
    for f, w in ((f1, w1), (f2, w2)):
        for g in (np.sin(f), np.cos(f)):
            out.append(np.stack([0.30 * w * g * (q > 1.1), 0 * x, w * g], -1))
    return out


def soft(o):
    """Shape keys: a travelling wave is made of two still waves."""
    n = len(o.data.vertices)
    co = np.zeros(n * 3, np.float32)
    o.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    o.shape_key_add(name="Rest")
    for i, d in enumerate(wind(co)):
        k = o.shape_key_add(name=f"Wind{i}")
        k.slider_min, k.slider_max = -2, 2
        k.data.foreach_set("co", (co + d).astype(np.float32).ravel())
    return o


# ----------------------------------------------------------------- colours
ROWS = [(0.00, INDIGO * 0.9), (0.22, mix(INDIGO, BLUE, 0.6)), (0.45, BLUE), (0.68, mix(BLUE, CYAN, 0.7)), (0.88, CYAN), (1.0, mix(CYAN, PALE, 0.6))]


def scales(a, v):
    """Feather pattern painted on the cloth."""
    rows = 6.5
    best = np.zeros(a.shape + (3,))
    done = np.zeros(a.shape, bool)
    b = v * rows
    for back in (0, 1):                            # this row, or the tip of the one before it
        k = np.floor(b) - back
        cols = 15
        x = a * cols + 0.5 * (k % 2)
        l = (x - np.floor(x)) * 2 - 1
        t = b - k                                  # 0 root .. 2 tip
        tip = 1.0 + 0.72 * np.sqrt(np.clip(1 - l * l, 0, 1))
        inside = (t <= tip) & ~done if back else np.zeros_like(done)
        if not back:
            continue
        rim = np.clip((tip - t) / 0.16, 0, 1)
        tone = np.clip((k + 0.6 * t) / rows, 0, 1)
        c = np.stack([np.interp(tone, [r[0] for r in ROWS], [r[1][i] for r in ROWS]) for i in range(3)], -1)
        c = c * (0.72 + 0.35 * np.clip(t / 1.5, 0, 1))[..., None]
        c = c * rim[..., None] + mix(c, PALE, 0.65) * (1 - rim)[..., None]
        shaft = (np.abs(l) < 0.07) & (t < tip - 0.15)
        c = np.where(shaft[..., None], mix(c, PALE, 0.35), c)
        best = np.where(inside[..., None], c, best)
        done |= inside
    k = np.floor(b)                                # what is left belongs to the row under it
    tone = np.clip((k + 0.35) / rows, 0, 1)
    c = np.stack([np.interp(tone, [r[0] for r in ROWS], [r[1][i] for r in ROWS]) for i in range(3)], -1) * 0.70
    best = np.where(done[..., None], best, c)
    pink = ss(0.55, 1.0, a) * ss(0.35, 1.0, v)
    return best * (1 - 0.55 * pink[..., None]) + PINK * 0.55 * pink[..., None]


def cloth_image():
    a, v = np.meshgrid((np.arange(1536) + 0.5) / 1536, (np.arange(768) + 0.5) / 768)
    c = np.clip(scales(a, v), 0, 1)
    c = np.clip(c.mean(-1, keepdims=True) * -0.35 + c * 1.35, 0, 1) ** 1.35      # richer under the sun
    c = np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)
    im = bpy.data.images.new("ClothFeathers", 1536, 768)
    im.pixels.foreach_set(np.concatenate([c, np.ones(a.shape + (1,))], -1).astype(np.float32).ravel())
    im.update()
    im.pack()
    return im


def m_cloth(name="Cloth", painted=True):
    n = h.base.Nodes(name)
    co = n.coord()
    uv = n.new("SeparateXYZ", Vector=n.new("UVMap", {"uv_map": "UVMap"}).outputs[0])
    sine = lambda s, f: n.new("Math", {"operation": "SINE"}, i0=n.new("Math", {"operation": "MULTIPLY"}, i0=s, i1=f).outputs[0]).outputs[0]
    weave = n.new("Math", {"operation": "MULTIPLY"}, i0=sine(uv.outputs[0], 900.0), i1=sine(uv.outputs[1], 560.0)).outputs[0]
    fold = n.noise(n.coord((1.0, 0.35, 1.0)), 5.5, 4, 0.5, 0.6)
    src = h.col_attr(n)
    if painted:
        src = n.new("TexImage", {"image": cloth_image()}, Vector=n.new("UVMap", {"uv_map": "UVMap"}).outputs[0]).outputs[0]
    c = h.shade(n, src, n.rng(fold, 0.32, 0.62, 0, 1), 0.78)
    nr = n.bump(fold, 0.30, 0.05)
    nr = n.bump(weave, 0.12, 0.003, nr)
    p = n.new("BsdfPrincipled", Base_Color=c, Roughness=0.62, Normal=nr)
    n.set(p, "Sheen Weight", 0.4)
    tr = n.new("BsdfTranslucent", Color=c, Normal=nr)
    return n.finish(n.mix_shader(0.38, p.outputs[0], tr.outputs[0]))


def m_gold():
    mt = h.m_gold()                                # a little less mirror, so it stays warm under a blue sky
    for p in mt.node_tree.nodes:
        if p.type == "BSDF_PRINCIPLED":
            for l in list(p.inputs["Metallic"].links):
                mt.node_tree.links.remove(l)
            p.inputs["Metallic"].default_value = 0.55
    return mt


def materials():
    return {"cloth": m_cloth(), "ribbon": m_cloth("Ribbon", False), "wood": h.m_wood("GliderWood", (1, 1, 1)), "gold": m_gold(), "feather": h.m_feather("GliderFeather", 0.03), "crystal": h.m_crystal(4.0, 1.0),
            "leather": h.simple("Leather", 0.65, bump=0.5), "rope": h.simple("Rope", 0.85, bump=0.6), "eye": h.simple("GemEye", 0.05, coat=1.0)}


# ------------------------------------------------------------------ parts
def cyl_ring(g, o, d, r, w, col=A(1, 1, 1)):
    d = unit(d)
    t = np.linspace(-1, 1, 5)
    g.tube([o + d * w * x for x in t], [r * 0.86, r, r * 1.04, r, r * 0.86], col, 14)


def build_glider(m, root):
    wings = []
    WOOD = A(0.58, 0.36, 0.19)
    for s, nm in ((-1, "L"), (1, "R")):
        hub = empty(f"Wing{nm}", (0, 0, 0), root)
        wings.append((s, hub))
        a, v = np.meshgrid(np.linspace(0, 1, 150), np.linspace(0, 1, 60), indexing="ij")
        cl = Geo()
        cl.grid(wing(a, v, s), PALE, uv=np.stack([a, v], -1))
        parts = [cl.build(f"Cloth{nm}", m["cloth"], hub)]
        # Hem with stitches along the back edge
        hem, wd, gd, fe = Geo(), Geo(), Geo(), Geo()
        aa = np.linspace(0, 1, 90)
        hem.tube(wing(aa, np.ones(90), s), 0.012, mix(CYAN, PALE, 0.4), 6)
        parts.append(hem.build(f"Hem{nm}", m["rope"], hub))
        # Front spar and battens of bent wood, with gold where they meet
        wd.tube(wing(np.linspace(0, 1, 60), np.zeros(60), s), np.linspace(0.062, 0.026, 60), WOOD, 12, bump=0.05)
        for i, r in enumerate(RIBS[1:]):
            vv = np.linspace(0, 1.0, 26)
            p = wing(np.full(26, r - 1e-4), vv, s, -0.022)
            wd.tube(p, np.linspace(0.030, 0.016, 26) * (1 - 0.25 * r), WOOD * 1.1, 8, bump=0.05)
            o = wing(np.array([r]), np.array([0.0]), s)[0]
            cyl_ring(gd, o, wing(np.array([min(r + 0.02, 1)]), np.array([0.0]), s)[0] - wing(np.array([r - 0.02]), np.array([0.0]), s)[0], 0.080 - 0.035 * r, 0.055)
        for r in (0.10, 0.31, 0.53, 0.74, 0.92):   # leather that ties the cloth to the spar
            o = wing(np.array([r]), np.array([0.0]), s)[0]
            d = wing(np.array([r + 0.02]), np.array([0.0]), s)[0] - o
            cyl_ring(hem, o, d, 0.066 - 0.030 * r, 0.035, A(0.42, 0.24, 0.14))
        # Real feathers behind the cloth, long ones at the tip
        n = 34
        for row, (ln, wdth, dz, cs) in enumerate(((0.74, 0.098, -0.030, (BLUE, mix(CYAN, PALE, 0.25), PINK)), (0.42, 0.080, -0.012, (INDIGO, BLUE, CYAN)))):
            for i in range(n):
                x = (i + 0.5 + 0.5 * row) / n
                if x > 1:
                    continue
                o = wing(np.array([x]), np.array([0.90]), s)[0] + A(0, 0, dz - 0.005 * (i % 2))
                ang = math.radians(4 + 58 * x ** 1.8 + rng.uniform(-1.5, 1.5))
                fe.feather(o, A(s * math.sin(ang), math.cos(ang), -0.10), A(0, 0, 1), ln * (0.62 + 0.62 * x ** 1.3) * rng.uniform(0.95, 1.05), wdth, cs[0], cs[1], 0.08, 12, s * 0.06, cs[2])
        tip = wing(np.array([1.0]), np.array([0.0]), s)[0]
        for i in range(9):                         # fan at the end of the wing
            ang = math.radians(24 + 7.5 * i)
            fe.feather(tip + A(-0.03 * s, 0.062 * i, -0.008 * i), A(s * math.cos(ang), math.sin(ang), 0.02), A(0, 0, 1), 0.98 - 0.035 * i, 0.098, BLUE, mix(CYAN, PALE, 0.25), 0.06, 13, s * 0.08, PINK)
        parts += [fe.build(f"Feathers{nm}", m["feather"], hub), wd.build(f"Battens{nm}", m["wood"], hub), gd.build(f"Rings{nm}", m["gold"], hub)]
        for o in parts:
            soft(o)

    # Body: keel, triangle to hold, ropes
    wd, gd, le, rp, cr, fe, ey = Geo(), Geo(), Geo(), Geo(), Geo(), Geo(), Geo()
    y0, y1 = lead(0) - 0.12, lead(0) + CHORD + 0.28
    yy = np.linspace(y0, y1, 24)
    kz = lambda y: 0.17 * np.sin(np.pi * np.clip((y - lead(0)) / CHORD, 0, 1) ** 0.75) - 0.055
    wd.tube(np.c_[0 * yy, yy, kz(yy)], np.interp(yy, [y0, 0, y1], [0.066, 0.060, 0.036]), WOOD, 14, bump=0.04)
    top = A(0, -0.10, kz(-0.10) - 0.03)
    grip = A(0.92, -0.10, BAR)
    for s in (-1, 1):
        e = grip * A(s, 1, 1)
        mid = (top + e) / 2 + A(0.07 * s, 0, 0.04)
        wd.tube(h.spline([top, mid, e], np.linspace(0, 1, 16)), 0.040, WOOD * 1.05, 12, bump=0.05)
        cyl_ring(gd, e, A(1, 0, 0), 0.066, 0.07)
        cyl_ring(gd, top + (e - top) * 0.10, e - top, 0.056, 0.05)
        cyl_ring(gd, top + (e - top) * 0.90, e - top, 0.056, 0.05)
        for k in range(9):                         # leather grip where the hand goes
            cyl_ring(le, A(s * (0.47 + 0.034 * k), -0.10, BAR), A(1, 0, 0), 0.056, 0.020, A(0.38, 0.17, 0.10) * (1 + 0.12 * (k % 2)))
        for r in (0.42, 0.84):                     # ropes from the handle to the front spar
            q = wing(np.array([r]), np.array([0.0]), s)[0]
            tt = np.linspace(0, 1, 14)[:, None]
            rp.tube(e + (q - e) * tt - A(0, 0, 0.05) * np.sin(np.pi * tt), 0.011, A(0.88, 0.78, 0.60), 6)
        q = wing(np.array([0.20]), np.array([1.0]), s)[0]
        tt = np.linspace(0, 1, 14)[:, None]
        rp.tube(e + (q - e) * tt - A(0, 0, 0.04) * np.sin(np.pi * tt), 0.010, A(0.88, 0.78, 0.60), 6)
        h.crystal(cr, e + A(0.05 * s, 0, 0), A(s, 0, -0.1), 0.16, 0.040, CYAN)
    wd.tube([A(x, -0.10, BAR) for x in np.linspace(-0.92, 0.92, 14)], 0.042, WOOD, 12, bump=0.04)

    # Golden bird head on the nose
    c = np.array([(0, y0 + 0.16, -0.05), (0, y0 - 0.02, 0.02), (0, y0 - 0.17, 0.14), (0, y0 - 0.33, 0.20), (0, y0 - 0.46, 0.17), (0, y0 - 0.54, 0.13)])
    t = np.linspace(0, 1, 26)
    gd.tube(h.spline(c, t), np.interp(t, [0, 0.2, 0.45, 0.65, 0.85, 1], [0.085, 0.115, 0.135, 0.150, 0.105, 0.050]), A(1, 1, 1), 22)
    bk = np.array([(0, y0 - 0.48, 0.165), (0, y0 - 0.60, 0.150), (0, y0 - 0.69, 0.105), (0, y0 - 0.715, 0.045)])
    t = np.linspace(0, 1, 12)
    wd.tube(h.spline(bk, t), 0.064 * (1 - t) ** 0.7 + 0.004, A(0.95, 0.62, 0.20), 14)
    for s in (-1, 1):
        o, d = A(0.122 * s, y0 - 0.36, 0.235), unit(A(0.86 * s, -0.42, 0.22))
        u1 = unit(np.cross(d, A(0, 0, 1)))
        u2 = np.cross(u1, d)
        for geo, rr, dep, col in ((cr, 0.056, 0.020, CYAN), (ey, 0.036, 0.034, A(0.01, 0.01, 0.03))):
            geo.grid([[o + d * dep * math.cos(b) + (u1 * math.cos(x) + u2 * math.sin(x)) * rr * math.sin(b) for x in np.arange(18) / 18 * TAU] for b in np.linspace(0.02, 1.9, 9)], col, True)
        for i in range(5):                         # feathers of the cheeks
            fe.feather(A(0.10 * s, y0 - 0.22 + 0.03 * i, 0.20 - 0.075 * i), A(0.55 * s, 1.0, 0.10 - 0.12 * i), A(s, 0, 0.3), 0.34, 0.050, INDIGO, BLUE, 0.12, 8, 0, CYAN)
    for i in range(7):                             # crest
        k = (i - 3) / 3
        fe.feather(A(0.035 * k, y0 - 0.30, 0.33 - 0.03 * abs(k)), A(0.42 * k, 0.85, 0.85 - 0.15 * abs(k)), A(0, -0.6, 1), 0.52 - 0.12 * abs(k), 0.045, BLUE, CYAN, 0.20, 10, 0, YELLOW)
    h.crystal(cr, A(0, y0 - 0.02, -0.10), A(0, -0.25, -1), 0.20, 0.052, VIOLET)
    for i in range(9):                             # tail fan
        k = (i - 4) / 4
        fe.feather(A(0.05 * k, y1 - 0.14, kz(y1) - 0.02 - 0.012 * abs(k)), A(0.62 * k, 1, -0.05), A(0, 0, 1), 1.02 - 0.26 * abs(k), 0.105, INDIGO if i % 2 else BLUE, CYAN, 0.06, 14, 0.05 * k, PINK)
    cyl_ring(gd, A(0, y1 - 0.10, kz(y1)), A(0, 1, 0), 0.062, 0.075)
    cyl_ring(gd, A(0, -0.10, kz(-0.1)), A(0, 1, 0), 0.085, 0.075)
    rb = Geo()                                     # ribbons
    for s in (-1, 1):
        for r, ln, col in ((0.42, 1.7, PINK), (1.0, 2.0, CYAN), (0.03, 2.2, YELLOW)):
            o = wing(np.array([r]), np.array([1.0]), s)[0] + A(0, 0, -0.03)
            t = np.linspace(0, 1, 60)
            mid = o + np.c_[0.10 * s * t + 0.05 * np.sin(t * 7 + r * 5), ln * t, -0.42 * t ** 1.5 + 0.05 * np.sin(t * 9 + r * 8)]
            tw = 0.5 * np.sin(t * 5 + r * 9)
            w = 0.045 * (1 - 0.35 * t)
            cr_ = np.c_[np.cos(tw), 0 * t, np.sin(tw)]
            P = np.stack([mid + cr_ * (w * k)[:, None] for k in (-1, 0, 1)], 1)
            rb.grid(P, np.array([[mix(col, PALE, 0.45 * x)] * 3 for x in t]))
    out = [wd.build("Keel", m["wood"], root), gd.build("Gold", m["gold"], root), le.build("Grips", m["leather"], root), rp.build("Ropes", m["rope"], root), cr.build("Crystals", m["crystal"], root, False), ey.build("Eyes", m["eye"], root)]
    for g, nm, mt in ((fe, "BodyFeathers", "feather"), (rb, "Ribbons", "ribbon")):
        soft(g.build(nm, m[mt], root))
    return wings


def build_player(root):
    """Simple blocky character, only for the video."""
    hang = empty("Hang", (0, -0.10, BAR), root)
    mats = {k: h.simple(k, r) for k, r in (("P_Skin", 0.45), ("P_Shirt", 0.55), ("P_Pants", 0.6))}

    def box(name, c, size, col, mat, par, bev=0.05):
        g = Geo()
        x, y, z = (v / 2 for v in size)
        g.raw([A(i * x, j * y, k * z) + A(*c) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], col)
        o = g.build(name, mats[mat], par, True)
        b = o.modifiers.new("b", "BEVEL")
        b.width, b.segments = bev, 3
        return o
    skin, shirt, pants = A(1.0, 0.62, 0.10), A(0.04, 0.30, 0.85), A(0.22, 0.28, 0.42)
    for s in (-1, 1):
        box(f"P_Arm{s}", (0.70 * s, 0, -0.38), (0.44, 0.44, 0.98), skin, "P_Skin", hang)
        box(f"P_Sleeve{s}", (0.70 * s, 0, -0.72), (0.47, 0.47, 0.36), shirt, "P_Shirt", hang)
    box("P_Torso", (0, 0, -1.32), (0.98, 0.48, 0.98), shirt, "P_Shirt", hang)
    g = Geo()
    g.lathe([(0.02, -0.82), (0.24, -0.82), (0.30, -0.76), (0.31, -0.50), (0.30, -0.28), (0.24, -0.22), (0.001, -0.22)], skin, 32)
    g.build("P_Head", mats["P_Skin"], hang)
    f = Geo()                                      # smile
    for s in (-1, 1):
        f.grid([[A(0.10 * s + 0.030 * r * math.cos(t), -0.300 - 0.012 * (1 - r), -0.45 + 0.055 * r * math.sin(t)) for t in np.arange(14) / 14 * TAU] for r in (0.02, 1.0)], A(0.02, 0.02, 0.03), True)
    f.tube([A(0.31 * math.sin(t), -0.316 * math.cos(t), -0.60 - 0.055 * math.cos(t * 3.0)) for t in np.linspace(-0.42, 0.42, 12)], 0.013, A(0.02, 0.02, 0.03), 6)
    f.build("P_Face", mats["P_Pants"], hang)
    legs = []
    for s in (-1, 1):
        hip = empty(f"Hip{s}", (0.25 * s, 0, -1.82), hang)
        box(f"P_Leg{s}", (0, 0, -0.48), (0.46, 0.46, 0.96), pants, "P_Pants", hip)
        legs.append((s, hip))
    return hang, legs


# ------------------------------------------------------------------ world
def build_world():
    w = bpy.data.worlds.new("Sky")
    sc = bpy.context.scene
    sc.world = w
    w.use_nodes = True
    t = w.node_tree
    t.nodes.clear()
    N, L = t.nodes.new, t.links.new
    tc, sep, rp, bg, out = N("ShaderNodeTexCoord"), N("ShaderNodeSeparateXYZ"), N("ShaderNodeValToRGB"), N("ShaderNodeBackground"), N("ShaderNodeOutputWorld")
    L(tc.outputs["Generated"], sep.inputs[0])
    L(sep.outputs[2], rp.inputs[0])
    e = rp.color_ramp.elements
    e[0].position, e[0].color, e[1].position, e[1].color = 0.0, (0.42, 0.78, 1.0, 1), 0.55, (0.015, 0.13, 0.62, 1)
    m = e.new(0.16)
    m.color = (0.12, 0.46, 0.95, 1)
    L(rp.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = 0.95
    L(bg.outputs[0], out.inputs[0])
    w.cycles.sampling_method = "NONE"
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy, sun.data.angle, sun.data.color = 4.6, 0.02, (1.0, 0.93, 0.80)
    sun.rotation_euler = Vector((0.55, 0.35, -0.80)).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(sun)

    move = empty("Moving")
    n = h.base.Nodes("Sea")
    co = n.coord()
    wv = n.math("ADD", n.math("MULTIPLY", n.noise(co, 0.35, 3), 0.6), n.math("MULTIPLY", n.noise(co, 1.6, 3), 0.4))
    c = n.ramp(n.noise(co, 0.05, 3), [(0.35, (0.005, 0.12, 0.30)), (0.65, (0.01, 0.34, 0.46))])
    p = n.new("BsdfPrincipled", Base_Color=c, Roughness=0.12, Normal=n.bump(wv, 0.30, 0.5))
    dist = n.new("CameraData").outputs[1]
    sea = n.mix_shader(n.rng(dist, 60, 230, 0, 1), p.outputs[0], n.new("Emission", Color=(0.36, 0.72, 0.96, 1), Strength=0.95).outputs[0])
    g = Geo()
    g.raw([(-400, -400, 0), (400, -400, 0), (400, 400, 0), (-400, 400, 0)], [(0, 1, 2, 3)], CYAN)
    g.build("Sea", n.finish(sea), move).location.z = -24
    # Islands
    n = h.base.Nodes("Island")
    p = n.new("BsdfPrincipled", Base_Color=h.shade(n, h.col_attr(n), n.rng(n.noise(n.coord(), 1.2, 5), 0.35, 0.65, 0, 1), 0.6), Roughness=0.9)
    im = n.finish(p.outputs[0])
    r2 = np.random.default_rng(4)
    for i, (x, y, r) in enumerate(((-34, -46, 15), (30, -58, 19), (-20, -100, 24), (52, -20, 13), (-60, -8, 17), (24, 34, 13), (-28, 46, 15), (4, 74, 18), (62, -90, 20), (-70, -80, 22))):
        g = Geo()
        L_ = np.linspace(-1, 1, 60)
        P, C = np.zeros((60, 60, 3)), np.zeros((60, 60, 3))
        for a, u in enumerate(L_):
            for b, v in enumerate(L_):
                d = math.hypot(u, v) + 0.22 * h.fb((u * 1.4 + i * 7, v * 1.4, 0), 1, 3)
                z = 0.34 * r * (1 - ss(0.15, 0.95, d)) * (0.75 + 0.6 * h.fb((u * 2 + i, v * 2, 3), 1.2, 5)) - 0.3
                P[a, b] = (u * r, v * r, z)
                C[a, b] = mix(A(0.96, 0.86, 0.62), mix(A(0.25, 0.62, 0.18), A(0.12, 0.42, 0.14), ss(1.5, 5, z)), ss(0.35, 0.9, z))
        g.grid(P, C)
        g.build(f"Island{i}", im, move).location = (x, y, -24)
    # Clouds
    n = h.base.Nodes("Cloud")
    p = n.new("BsdfPrincipled", Base_Color=(0.96, 0.97, 1.0, 1), Roughness=1.0)
    n.set(p, "Emission Color", (0.60, 0.78, 1.0, 1))
    n.set(p, "Emission Strength", 0.30)
    cm = n.finish(p.outputs[0])
    for i in range(20):
        g = Geo()
        k = r2.uniform(1.4, 3.4)
        for j in range(15):
            q = A(r2.normal(0, 1.15), r2.normal(0, 0.6), 0)
            rr = 0.82 * math.exp(-0.32 * (q[0] ** 2 + q[1] ** 2)) + 0.28
            q[2] = rr * r2.uniform(0.2, 0.6)
            off = r2.uniform(0, 40, 3)
            g.grid([[q * k + unit(A(math.sin(b) * math.cos(a), math.sin(b) * math.sin(a), max(math.cos(b), -0.35))) * rr * k * (1 + 0.16 * h.fb(A(math.sin(b) * math.cos(a), math.sin(b) * math.sin(a), math.cos(b)) + off, 2.2, 4)) for a in np.arange(26) / 26 * TAU] for b in np.linspace(0.02, 3.12, 16)], PALE, True)
        x = r2.uniform(9, 34) * r2.choice([-1, 1])
        g.build(f"Cloud{i:02d}", cm, move).location = (x, r2.uniform(-85, 40), r2.uniform(-9, 9))
    # Streaks of wind and loose feathers that pass by
    n = h.base.Nodes("Streak")
    uv = n.new("SeparateXYZ", Vector=n.new("UVMap", {"uv_map": "UVMap"}).outputs[0])
    fade = n.math("MULTIPLY", n.math("MULTIPLY", n.rng(uv.outputs[0], 0, 0.4, 0, 1), n.rng(uv.outputs[0], 0.6, 1, 1, 0)), 0.42)
    sm = n.finish(n.mix_shader(fade, n.new("BsdfTransparent").outputs[0], n.new("Emission", Color=(0.9, 0.97, 1, 1), Strength=1.0).outputs[0]))
    fly = []
    for i in range(26):
        g = Geo()
        t = np.linspace(0, 1, 30)
        ln = r2.uniform(1.6, 3.4)
        P = np.c_[0.10 * np.sin(t * 5 + i), ln * (t - 0.5), 0.10 * np.sin(t * 6 + i * 2)]
        g.tube(P, 0.008, PALE, 5)
        fly.append((g.build(f"Streak{i:02d}", sm), 11.0, 1.0))
    f = h.m_feather("LooseFeather", 0.03)
    for i in range(9):
        g = Geo()
        cs = [(BLUE, CYAN, PALE), (VIOLET, PINK, PALE), (INDIGO, BLUE, CYAN)][i % 3]
        g.feather(A(0, -0.15, 0), A(0, 1, 0), A(0, 0, 1), 0.32, 0.05, *cs[:2], 0.2, 9, 0.1, cs[2])
        fly.append((g.build(f"Loose{i}", f), 5.0, 0.0))
    return move, fly


# -------------------------------------------------------------- animation
def animate(root, wings, hang, legs, move, fly):
    F = np.arange(1, END + 1)
    T = (F - 1) / FPS
    gust = 1 + 0.35 * np.sin(T * 1.3) + 0.25 * np.sin(T * 2.9 + 1)
    for me in [o.data for o in bpy.data.objects if o.type == "MESH" and o.data.shape_keys]:
        sk = me.shape_keys
        for i, val in enumerate((np.cos(W1 * T), -np.sin(W1 * T), np.cos(W2 * T), -np.sin(W2 * T))):
            key(sk, f'key_blocks["Wind{i}"].value', F, val * gust)
    turn = 0.34 * np.exp(-((T - 9.2) / 1.1) ** 2) - 0.14 * np.sin(T * 0.8)
    key(root, "location", F, np.c_[0.12 * np.sin(T * 0.9), 0.06 * np.sin(T * 1.1), 0.16 * np.sin(T * 1.5) + 0.03 * np.sin(T * 6.1)])
    key(root, "rotation_euler", F, np.c_[0.045 * np.sin(T * 1.5 + 1.2) + 0.012 * np.sin(T * 7), turn + 0.012 * np.sin(T * 5.3), 0.05 * np.sin(T * 0.7)])
    for s, hub in wings:
        key(hub, "rotation_euler", F, np.c_[0 * T, -s * (0.022 * np.sin(T * 2.6 + 0.4 * s) * gust + 0.010 * np.sin(T * 7.7 + s)), 0 * T])
    key(hang, "rotation_euler", F, np.c_[0.62 + 0.07 * np.sin(T * 1.5 - 0.6), 0.30 * np.roll(turn, 4) + 0.03 * np.sin(T * 1.9), 0 * T])
    for s, hip in legs:
        key(hip, "rotation_euler", F, np.c_[0.18 + 0.16 * np.sin(T * 2.4 + 1.3 * s), 0 * T, 0 * T])
    key(move, "location", F, np.c_[0 * T, 5.0 * T, 0 * T])
    r = np.random.default_rng(8)
    for o, speed, streak in fly:
        span, y0 = 15.0, r.uniform(0, 15)
        x, z = r.uniform(-4.5, 4.5), r.uniform(-3.4, 1.8)
        if abs(z) < 0.7:
            z += 1.1 * np.sign(z)
        y = (y0 + speed * T) % span - span / 2
        key(o, "location", F, np.c_[x + 0.2 * np.sin(T * 2 + x), y, z + 0.18 * np.sin(T * 2.3 + z)])
        key(o, "scale", F, np.repeat(np.clip((1 - np.abs(y) / (span / 2)) * 5, 1e-3, 1)[:, None], 3, 1))
        if not streak:
            key(o, "rotation_euler", F, np.c_[1.2 * np.sin(T * 3 + x), 2.0 * T + z, T * 1.5])
    # Three shots
    cams = []
    sc = bpy.context.scene
    for i, (f0, f1, p0, p1, t0, t1, lens) in enumerate(((1, 88, (-4.6, 5.6, 3.3), (-1.4, 6.9, 2.6), (0, 0.45, -0.15), (0.1, 0.40, -0.2), 34), (89, 172, (4.8, -6.4, -1.9), (1.4, -8.0, -1.0), (0, 0, -1.25), (0, 0, -1.05), 36), (173, 264, (-8.4, -6.8, 1.6), (-9.4, 0.8, 2.6), (0, 0.2, -0.9), (0, 0.2, -0.8), 40))):
        cam = bpy.data.objects.new(f"Shot{i + 1}", bpy.data.cameras.new(f"Shot{i + 1}"))
        cam.data.lens, cam.data.clip_end = lens, 900
        sc.collection.objects.link(cam)
        k = ss(0, 1, (F - f0) / (f1 - f0)) * 0.6 + np.clip((F - f0) / (f1 - f0), 0, 1) * 0.4
        key(cam, "location", F, A(*p0) * (1 - k[:, None]) + A(*p1) * k[:, None] + np.c_[0.010 * np.sin(T * 9), 0 * T, 0.012 * np.sin(T * 11)])
        tg = empty(f"Target{i + 1}")
        key(tg, "location", F, A(*t0) * (1 - k[:, None]) + A(*t1) * k[:, None])
        c = cam.constraints.new("TRACK_TO")
        c.target, c.track_axis, c.up_axis = tg, "TRACK_NEGATIVE_Z", "UP_Y"
        mk = sc.timeline_markers.new(f"Shot{i + 1}", frame=f0)
        mk.camera = cam
        cams.append((f0, f1, cam))
    return cams


# ------------------------------------------------------------- game export
def game(m, root, out):
    import export_game as ex
    tex = os.path.join(out, "textures")
    os.makedirs(tex, exist_ok=True)
    sc = bpy.context.scene
    sc.cycles.samples, sc.cycles.use_denoising = 4, False
    soft_ = ("Cloth", "Feathers", "BodyFeathers", "Ribbons")
    keep = {"Cloth": 0.16, "Hem": 0.35, "Battens": 0.40, "Rings": 0.35, "Feathers": 0.62, "Keel": 0.35, "Gold": 0.35, "Grips": 0.3, "Ropes": 0.4, "BodyFeathers": 0.6, "Ribbons": 0.7}
    groups = {"WingL": ["ClothL", "HemL", "BattensL", "FeathersL"], "WingR": ["ClothR", "HemR", "BattensR", "FeathersR"], "Body": ["Keel", "Grips", "Ropes", "BodyFeathers", "Eyes"], "Trim": ["Gold", "RingsL", "RingsR"], "Streamers": ["Ribbons"], "Gems": ["Crystals"]}
    size = {"WingL": 1024, "WingR": 1024, "Body": 1024, "Trim": 512, "Streamers": 256, "Gems": 256}
    total = 0
    for name, parts in groups.items():
        for p in parts:
            o = bpy.data.objects[p]
            o.shape_key_clear()
            base_ = p[:-1] if p[-1] in "LR" and p[:-1] in keep else p
            if base_ in keep:
                ex.select(o)
                d = o.modifiers.new("d", "DECIMATE")
                d.ratio = keep[base_]
                bpy.ops.object.modifier_apply(modifier="d")
            bm = bmesh.new()
            bm.from_mesh(o.data)
            if base_ not in soft_:
                bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-4)
                bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            lay = bm.faces.layers.int.new("two")
            for f in bm.faces:
                f[lay] = base_ in soft_
            bm.to_mesh(o.data)
            bm.free()
        obs = [bpy.data.objects[p] for p in parts]
        ex.select(*obs)
        if len(obs) > 1:
            bpy.ops.object.join()
        o = obs[0]
        old = o.parent
        o.name = o.data.name = name + "Mesh"
        if old.type == "EMPTY" and old.name != "Glider":
            o.parent = root
        ex.unwrap(o)
        ims = {}
        for kind in ("color", "normal"):
            im = bpy.data.images.new(f"{name}_{kind}", size[name], size[name])
            if kind == "normal":
                im.colorspace_settings.name = "Non-Color"
            undo = []
            for mt in {s.material for s in o.material_slots}:
                t = mt.node_tree
                tx = t.nodes.new("ShaderNodeTexImage")
                tx.image = im
                t.nodes.active = tx
                undo.append((t, tx))
                if kind == "color":
                    outn = next(n for n in t.nodes if n.type == "OUTPUT_MATERIAL")
                    p = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")
                    em = t.nodes.new("ShaderNodeEmission")
                    was = outn.inputs[0].links[0].from_socket
                    t.links.new(p.inputs["Base Color"].links[0].from_socket, em.inputs[0])
                    t.links.new(em.outputs[0], outn.inputs[0])
                    undo.append((t, em, was, outn))
            ex.select(o)
            bpy.ops.object.bake(type="EMIT" if kind == "color" else "NORMAL", margin=5)
            for u in undo:
                if len(u) == 4:
                    u[0].links.new(u[2], u[3].inputs[0])
                u[0].nodes.remove(u[1])
            im.filepath_raw, im.file_format = os.path.join(tex, f"{name}_{kind}.png"), "PNG"
            im.save()
            im.pack()
            ims[kind] = im
        n = h.base.Nodes(name + "Mat")
        uv = n.new("UVMap", {"uv_map": "Bake"}).outputs[0]
        nm = n.new("NormalMap", {"uv_map": "Bake"}, Color=n.new("TexImage", {"image": ims["normal"]}, Vector=uv).outputs[0])
        q = n.new("BsdfPrincipled", Base_Color=n.new("TexImage", {"image": ims["color"]}, Vector=uv).outputs[0], Roughness={"Trim": 0.32, "Gems": 0.15}.get(name, 0.7), Metallic=1.0 if name == "Trim" else 0.0, Normal=nm.outputs[0])
        o.data.materials.clear()
        o.data.materials.append(n.finish(q.outputs[0]))
        bm = bmesh.new()
        bm.from_mesh(o.data)
        lay = bm.faces.layers.int["two"]
        for f in bm.faces:
            f.material_index = 0
        two = [f for f in bm.faces if f[lay]]
        if two:                                    # back side for cloth and feathers
            g = bmesh.ops.duplicate(bm, geom=two)["geom"]
            bmesh.ops.reverse_faces(bm, faces=[f for f in g if isinstance(f, bmesh.types.BMFace)])
        bm.to_mesh(o.data)
        bm.free()
        for x in [u.name for u in o.data.uv_layers if u.name != "Bake"]:
            o.data.uv_layers.remove(o.data.uv_layers[x])
        for x in list(o.data.color_attributes):
            o.data.color_attributes.remove(x)
        o.data.calc_loop_triangles()
        total += len(o.data.loop_triangles)
        print("TRI", name, len(o.data.loop_triangles))
    print("TRI total", total)
    root.scale = [2.0] * 3
    bpy.ops.export_scene.gltf(filepath=os.path.join(out, "glider_game.glb"), export_format="GLB", export_image_format="JPEG", export_jpeg_quality=90, export_animations=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--still", nargs="*", type=int, default=[])
    ap.add_argument("--frames", nargs=2, type=int)
    ap.add_argument("--game", action="store_true")
    ap.add_argument("--samples", type=int, default=6)
    ap.add_argument("--size", nargs=2, type=int, default=(960, 540))
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    os.makedirs(os.path.join(out, "frames"), exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    h.base.setup_render(a.samples)
    sc = bpy.context.scene
    m = materials()
    root = empty("Glider")
    wings = build_glider(m, root)
    if a.game:
        return game(m, root, out)
    hang, legs = build_player(root)
    move, fly = build_world()
    cams = animate(root, wings, hang, legs, move, fly)
    for mt in bpy.data.materials:
        mt.cycles.emission_sampling = "NONE"
    sc.view_settings.look = "AgX - High Contrast"
    sc.view_settings.exposure = 0.25
    sc.frame_start, sc.frame_end, sc.render.fps = 1, END, FPS
    sc.render.resolution_x, sc.render.resolution_y = a.size
    sc.render.use_motion_blur, sc.render.motion_blur_shutter = True, 0.4
    cy = sc.cycles
    cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces, cy.transparent_max_bounces, cy.adaptive_threshold = 4, 2, 2, 8, 0.04
    cy.denoising_prefilter = "FAST"
    if not a.frames:
        sc.camera = cams[0][2]
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "glider.blend"), compress=True)
    for f in a.still or (range(a.frames[0], a.frames[1] + 1) if a.frames else []):
        p = os.path.join(out, "frames", f"{'still' if a.still else 'f'}_{f:04d}.png")
        if a.frames and os.path.exists(p):
            continue
        sc.camera = next(c for x, y, c in cams if x <= f <= y)
        sc.frame_set(f)
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        print("frame", f, flush=True)


if __name__ == "__main__":
    main()
