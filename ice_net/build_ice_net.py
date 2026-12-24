"""
Realistic ice landing net, generated entirely from code in Blender.

    pip install bpy            # or: blender -b -P build_ice_net.py -- [options]
    python build_ice_net.py --out out --render hero --samples 200
    python build_ice_net.py --out out --save            # writes ice_net.blend

1 Blender unit = the radius of the hoop. The hoop lies on XY, the handle
leaves along +X and the bag hangs along -Z.
"""
import argparse
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector, noise

TAU = math.tau
HANDLE_TILT = math.radians(9)
SEED = 7


# --------------------------------------------------------------------------
# Mesh helpers
# --------------------------------------------------------------------------
class MeshBuilder:
    """Collects many small pieces into one mesh, with UVs."""

    def __init__(self):
        self.v, self.f, self.uv, self.n = [], [], [], 0

    def add_grid(self, pts, close_u=True, close_v=False, uv_scale=(1, 1), cap=False, v_at=None):
        """pts: (rings, sides, 3). v_at: optional V coordinate per ring."""
        rings, sides, _ = pts.shape
        base = self.n
        self.v.append(pts.reshape(-1, 3))
        self.n += rings * sides
        ri = np.arange(rings if close_v else rings - 1)
        si = np.arange(sides if close_u else sides - 1)
        r, s = np.meshgrid(ri, si, indexing="ij")
        r2, s2 = (r + 1) % rings, (s + 1) % sides
        quads = np.stack([r * sides + s, r * sides + s2, r2 * sides + s2, r2 * sides + s], -1)
        self.f.append(quads.reshape(-1, 4) + base)
        nv = rings if close_v else rings - 1
        u0, u1 = s / sides * uv_scale[0], (s + 1) / sides * uv_scale[0]
        va = np.arange(rings + 1) / nv * uv_scale[1] if v_at is None else np.asarray(v_at, float)
        v0, v1 = va[r], va[r + 1]
        self.uv.append(np.stack([np.stack([u0, v0], -1), np.stack([u1, v0], -1),
                                 np.stack([u1, v1], -1), np.stack([u0, v1], -1)], 2).reshape(-1, 4, 2))
        if cap:
            for ring, flip in ((0, True), (rings - 1, False)):
                self._cap(pts[ring], base + ring * sides, flip)

    def _cap(self, ring, start, flip):
        k = len(ring)
        self.v.append(ring.mean(0)[None])
        c = self.n
        self.n += 1
        a = np.arange(k)
        b = (a + 1) % k
        order = (b, a) if flip else (a, b)
        self.f.append(np.stack([start + order[0], start + order[1], np.full(k, c)], -1))
        self.uv.append(np.full((k, 3, 2), 0.5))

    def add_raw(self, verts, faces):
        verts, faces = np.asarray(verts, float), np.asarray(faces, int)
        self.v.append(verts)
        self.f.append(faces + self.n)
        self.n += len(verts)
        self.uv.append(np.zeros((*faces.shape, 2)))

    def build(self, name, mat=None, parent=None, sharp=None):
        verts = np.concatenate(self.v)
        loops = np.concatenate([f.reshape(-1) for f in self.f])
        sizes = np.concatenate([np.full(len(f), f.shape[1]) for f in self.f])
        starts = np.concatenate([[0], np.cumsum(sizes)[:-1]])
        me = bpy.data.meshes.new(name)
        me.vertices.add(len(verts))
        me.vertices.foreach_set("co", verts.astype(np.float32).ravel())
        me.loops.add(len(loops))
        me.loops.foreach_set("vertex_index", loops.astype(np.int32))
        me.polygons.add(len(sizes))
        me.polygons.foreach_set("loop_start", starts.astype(np.int32))
        uv = me.uv_layers.new(name="UVMap")
        uv.data.foreach_set("uv", np.concatenate([u.reshape(-1, 2) for u in self.uv]).astype(np.float32).ravel())
        me.update(calc_edges=True)
        me.validate()
        me.shade_smooth()
        if sharp:
            me.set_sharp_from_angle(angle=math.radians(sharp))
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        if mat:
            me.materials.append(mat)
        ob.parent = parent
        return ob


def frames(path, closed=False):
    """Parallel transport frames along a polyline."""
    p = np.asarray(path, float)
    if closed:
        t = np.roll(p, -1, 0) - np.roll(p, 1, 0)
    else:
        t = np.gradient(p, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-12
    ref = np.array([0, 0, 1.0]) if abs(t[0][2]) < 0.9 else np.array([1.0, 0, 0])
    n = np.cross(t[0], ref)
    n /= np.linalg.norm(n)
    ns = [n]
    for i in range(1, len(p)):
        n = ns[-1] - t[i] * np.dot(ns[-1], t[i])
        ns.append(n / (np.linalg.norm(n) + 1e-12))
    ns = np.array(ns)
    return t, ns, np.cross(t, ns)


def sweep(mb, path, radius, sides=12, closed=False, rope_pitch=0.0, phase=0.0, lobe=0.24, cap=True, uv_len=None):
    """Tube along a path. rope_pitch > 0 gives a real three strand twisted cord."""
    p = np.asarray(path, float)
    _, n, b = frames(p, closed)
    r = np.broadcast_to(np.asarray(radius, float), (len(p),))
    seg = np.linalg.norm(np.diff(p, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    a = np.arange(sides) / sides * TAU
    prof = np.ones(sides)
    twist = np.zeros(len(p))
    if rope_pitch:
        prof = (1 - lobe) + lobe * np.abs(np.cos(1.5 * a)) ** 0.7
        turns = s[-1] / rope_pitch
        if closed:
            turns = max(1, round(turns * 3)) / 3
        twist = s / s[-1] * turns * TAU + phase
    ang = a[None] + twist[:, None]
    rr = (r[:, None] * prof[None])[..., None]
    pts = p[:, None] + rr * (np.cos(ang)[..., None] * n[:, None] + np.sin(ang)[..., None] * b[:, None])
    mb.add_grid(pts, close_v=closed, cap=cap and not closed, uv_scale=(1, uv_len or max(1.0, s[-1] / 0.05)))


def round_profile(points, seg=4):
    """points: (x, r, bevel). Replaces hard corners by small arcs."""
    out = []
    for i, (x, r, bev) in enumerate(points):
        p = np.array([x, r], float)
        if bev <= 0 or i in (0, len(points) - 1):
            out.append(p)
            continue
        a, c = np.array(points[i - 1][:2], float), np.array(points[i + 1][:2], float)
        da, dc = a - p, c - p
        la, lc = np.linalg.norm(da), np.linalg.norm(dc)
        d = min(bev, la * 0.48, lc * 0.48)
        pa, pc = p + da / la * d, p + dc / lc * d
        for k in range(seg + 1):
            t = k / seg
            out.append((1 - t) ** 2 * pa + 2 * t * (1 - t) * p + t * t * pc)
    return np.array(out)


def lathe(mb, points, sides=64, seg=4, mod=None, subdiv=0.0):
    """Surface of revolution around +X. mod(x, angle, r) -> r adds flutes, knurling..."""
    prof = round_profile(points, seg)
    if subdiv:
        dense = [prof[0]]
        for p, q in zip(prof[:-1], prof[1:]):
            k = max(1, int(np.linalg.norm(q - p) / subdiv))
            dense += [p + (q - p) * (j + 1) / k for j in range(k)]
        prof = np.array(dense)
    a = np.arange(sides) / sides * TAU
    x = np.repeat(prof[:, 0:1], sides, 1)
    r = np.repeat(prof[:, 1:2], sides, 1)
    if mod:
        r = mod(x, a[None], r)
    pts = np.stack([x, r * np.cos(a), r * np.sin(a)], -1)
    arc = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(prof, axis=0), axis=1))])
    mb.add_grid(pts, uv_scale=(2, 1), v_at=arc / 0.23)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def fbm(p, scale, octaves=4):
    return noise.fractal(Vector(p) * scale, 1.0, 2.0, octaves)


def apply_modifiers(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    old = ob.data
    ob.modifiers.clear()
    ob.data = me
    me.name = ob.name
    bpy.data.meshes.remove(old)
    me.shade_smooth()


def fuse(ob, voxel, smooth=2, decimate=None):
    """Voxel union: overlapping ice becomes a single clean refractive body."""
    m = ob.modifiers.new("Remesh", "REMESH")
    m.mode = "VOXEL"
    m.voxel_size = voxel
    m.use_smooth_shade = True
    if smooth:
        s = ob.modifiers.new("Smooth", "SMOOTH")
        s.factor, s.iterations = 0.5, smooth
    if decimate:
        d = ob.modifiers.new("Decimate", "DECIMATE")
        d.ratio = decimate
    apply_modifiers(ob)


# --------------------------------------------------------------------------
# Materials (Cycles, procedural)
# --------------------------------------------------------------------------
class Nodes:
    def __init__(self, name):
        self.mat = bpy.data.materials.new(name)
        self.mat.use_nodes = True
        self.t = self.mat.node_tree
        self.t.nodes.clear()
        self.out = self.t.nodes.new("ShaderNodeOutputMaterial")

    def new(self, kind, props=None, **inputs):
        n = self.t.nodes.new("ShaderNode" + kind)
        for k, v in (props or {}).items():
            setattr(n, k, v)
        for k, v in inputs.items():
            self.set(n, k.replace("_", " "), v)
        return n

    def set(self, n, key, v):
        sock = n.inputs[int(key[1:])] if key[0] == "i" and key[1:].isdigit() else n.inputs[key]
        if isinstance(v, bpy.types.NodeSocket):
            self.t.links.new(v, sock)
        else:
            sock.default_value = v

    def coord(self, scale=(1, 1, 1), kind="Object"):
        tc = self.new("TexCoord")
        return self.new("Mapping", Vector=tc.outputs[kind], Scale=scale).outputs[0]

    def noise(self, vec, scale, detail=6, rough=0.55, distortion=0.0):
        return self.new("TexNoise", Vector=vec, Scale=scale, Detail=detail, Roughness=rough,
                        Distortion=distortion).outputs[0]

    def ramp(self, fac, stops):
        n = self.new("ValToRGB", Fac=fac)
        el = n.color_ramp.elements
        while len(el) < len(stops):
            el.new(0.5)
        for e, (pos, col) in zip(el, stops):
            e.position = pos
            e.color = (*col, 1) if len(col) == 3 else col
        return n.outputs[0]

    def rng(self, fac, a, b, c, d):
        return self.new("MapRange", Value=fac, From_Min=a, From_Max=b, To_Min=c, To_Max=d).outputs[0]

    def math(self, op, a, b=0.0):
        return self.new("Math", {"operation": op, "use_clamp": op in ("ADD", "MULTIPLY")}, i0=a, i1=b).outputs[0]

    def bump(self, height, strength, dist, normal=None):
        kw = {"Normal": normal} if normal else {}
        return self.new("Bump", Height=height, Strength=strength, Distance=dist, **kw).outputs[0]

    def mix_shader(self, fac, a, b):
        return self.new("MixShader", i0=fac, i1=a, i2=b).outputs[0]

    def up_facing(self):
        g = self.new("NewGeometry")
        return self.new("SeparateXYZ", Vector=g.outputs["Normal"]).outputs[2]

    def finish(self, surface, volume=None):
        self.set(self.out, "Surface", surface)
        if volume:
            self.set(self.out, "Volume", volume)
        return self.mat


def frost_bsdf(n, tint=(0.86, 0.94, 1.0), normal=None):
    kw = {"Normal": normal} if normal else {}
    p = n.new("BsdfPrincipled", Base_Color=(*tint, 1), Roughness=0.62, IOR=1.31, **kw)
    n.set(p, "Subsurface Weight", 0.6)
    n.set(p, "Subsurface Radius", (0.6, 0.85, 1.0))
    n.set(p, "Subsurface Scale", 0.03)
    n.set(p, "Specular IOR Level", 0.6)
    return p.outputs[0]


def mat_ice(name="Ice", frost_lo=0.61, frost_hi=0.84, tint=(0.74, 0.95, 1.0), up=0.17, absorb=4.5):
    n = Nodes(name)
    co = n.coord()
    big, fine = n.noise(co, 5, 5), n.noise(co, 60, 6, 0.65)
    # Hairline fractures: the thin level set of a stretched noise field.
    cracks = n.math("ABSOLUTE", n.math("SUBTRACT", n.noise(co, 6.5, 7, 0.6, 1.4), 0.5))
    h = n.math("ADD", n.math("MULTIPLY", big, 0.6), n.math("MULTIPLY", fine, 0.16))
    nrm = n.bump(h, 0.55, 0.02)
    glass = n.new("BsdfGlass", Color=(*tint, 1), IOR=1.31, Normal=nrm,
                  Roughness=n.rng(n.noise(co, 14), 0.35, 0.7, 0.02, 0.22)).outputs[0]
    # Let light reach what is frozen inside the ice.
    lp = n.new("LightPath").outputs["Is Shadow Ray"]
    glass = n.mix_shader(lp, glass, n.new("BsdfTransparent", Color=(0.80, 0.93, 0.98, 1)).outputs[0])
    mask = n.math("ADD", n.math("MULTIPLY", n.noise(co, 7, 9, 0.7), 1.0), n.math("MULTIPLY", n.up_facing(), up))
    veins = n.math("MULTIPLY", n.rng(cracks, 0.0, 0.010, 1, 0), 0.22)
    fac = n.math("ADD", n.rng(mask, frost_lo, frost_hi, 0.0, 0.92), veins)
    frost = frost_bsdf(n, normal=n.bump(n.noise(co, 170, 4, 0.7), 0.7, 0.008))
    vol = n.new("VolumeAbsorption", Color=(0.16, 0.78, 0.90, 1), Density=absorb).outputs[0]
    return n.finish(n.mix_shader(fac, glass, frost), vol)


def mat_crystal():
    n = Nodes("Snowflake crystal")
    co = n.coord()
    nrm = n.bump(n.noise(co, 45, 5), 0.35, 0.006)
    glass = n.new("BsdfGlass", Color=(0.90, 0.98, 1, 1), IOR=1.31, Roughness=0.06, Normal=nrm).outputs[0]
    lp = n.new("LightPath").outputs["Is Shadow Ray"]
    glass = n.mix_shader(lp, glass, n.new("BsdfTransparent", Color=(0.9, 0.97, 1, 1)).outputs[0])
    fres = n.new("LayerWeight", Blend=0.35).outputs["Facing"]
    fac = n.math("ADD", n.rng(n.noise(co, 22, 6, 0.7), 0.38, 0.62, 0.30, 0.80), n.math("MULTIPLY", fres, 0.35))
    return n.finish(n.mix_shader(fac, glass, frost_bsdf(n, (0.93, 0.98, 1.0))))


def mat_hoar():
    n = Nodes("Hoarfrost")
    p = frost_bsdf(n, (0.95, 0.98, 1.0))
    tr = n.new("BsdfTranslucent", Color=(0.92, 0.97, 1, 1)).outputs[0]
    return n.finish(n.mix_shader(0.35, p, tr))


def mat_rope(name, base, dark, frost=True):
    n = Nodes(name)
    co = n.coord()
    col = n.ramp(n.noise(co, 9, 8, 0.65), [(0.3, dark), (0.7, base)])
    fibres = n.noise(n.coord((1, 1, 1)), 420, 3, 0.7)
    p = n.new("BsdfPrincipled", Base_Color=col, Roughness=0.78, Normal=n.bump(fibres, 0.55, 0.003))
    n.set(p, "Sheen Weight", 0.35)
    n.set(p, "Sheen Roughness", 0.4)
    if not frost:
        return n.finish(p.outputs[0])
    g = n.new("NewGeometry")
    z = n.new("SeparateXYZ", Vector=g.outputs["Position"]).outputs[2]
    near_rim = n.rng(z, -0.75, -0.02, -0.12, 0.20)
    mask = n.math("ADD", n.math("ADD", n.noise(co, 16, 8, 0.75), near_rim), n.math("MULTIPLY", n.up_facing(), 0.14))
    fac = n.rng(mask, 0.62, 0.80, 0.0, 0.9)
    frost_s = frost_bsdf(n, (0.92, 0.97, 1.0), n.bump(n.noise(co, 300, 3), 0.8, 0.004))
    return n.finish(n.mix_shader(fac, p.outputs[0], frost_s))


def frosted(n, shader, co, lo, hi, up=0.35, near=None):
    """Lays a rime layer over any shader, mostly on the faces that look up."""
    mask = n.math("ADD", n.noise(co, 11, 10, 0.72), n.math("MULTIPLY", n.up_facing(), up))
    if near:
        x = n.new("SeparateXYZ", Vector=co).outputs[0]
        mask = n.math("ADD", mask, n.rng(x, near[0], near[1], near[2], near[3]))
    fac = n.rng(mask, lo, hi, 0.0, 0.95)
    fr = frost_bsdf(n, (0.93, 0.97, 1.0), n.bump(n.noise(co, 210, 4, 0.7), 0.9, 0.006))
    return n.mix_shader(fac, shader, fr)


def mat_anodized(name="Anodized blue", col=(0.012, 0.075, 0.30), rough=0.30, frost=(0.72, 0.92)):
    n = Nodes(name)
    co = n.coord()
    lines = n.noise(n.coord((160, 3, 3)), 4, 4, 0.6)       # lathe marks
    wear = n.rng(n.noise(co, 24, 8, 0.7), 0.35, 0.75, -0.07, 0.13)
    r = n.math("ADD", n.math("ADD", rough, wear), n.math("MULTIPLY", lines, 0.06))
    p = n.new("BsdfPrincipled", Base_Color=(*col, 1), Metallic=1.0, Roughness=r, Normal=n.bump(lines, 0.10, 0.002))
    n.set(p, "Coat Weight", 0.25)
    n.set(p, "Coat Roughness", 0.12)
    return n.finish(frosted(n, p.outputs[0], co, *frost))


def mat_aluminium():
    n = Nodes("Brushed aluminium")
    co = n.coord()
    brush = n.noise(n.coord((2.0, 130, 130)), 3, 6, 0.65)
    smudge = n.noise(co, 9, 6, 0.6)
    r = n.math("ADD", n.rng(brush, 0.3, 0.7, 0.20, 0.36), n.rng(smudge, 0.4, 0.75, 0.0, 0.14))
    col = n.ramp(smudge, [(0.3, (0.58, 0.60, 0.62)), (0.75, (0.76, 0.78, 0.80))])
    p = n.new("BsdfPrincipled", Base_Color=col, Metallic=1.0, Roughness=r, Normal=n.bump(brush, 0.12, 0.002))
    return n.finish(frosted(n, p.outputs[0], co, 0.78, 1.0, 0.25, near=(0.5, 1.0, 0.22, -0.15)))


def mat_steel():
    n = Nodes("Steel")
    p = n.new("BsdfPrincipled", Base_Color=(0.55, 0.56, 0.58, 1), Metallic=1.0, Roughness=0.24)
    return n.finish(p.outputs[0])


def mat_rubber(name, col, rough=0.62):
    n = Nodes(name)
    co = n.coord()
    dust = n.noise(co, 13, 8, 0.7)
    c = n.ramp(dust, [(0.35, col), (0.85, tuple(min(1, x * 1.9 + 0.012) for x in col))])
    grain = n.noise(co, 380, 3, 0.6)
    p = n.new("BsdfPrincipled", Base_Color=c, Roughness=n.rng(dust, 0.3, 0.8, rough - 0.10, rough + 0.12),
              Normal=n.bump(grain, 0.25, 0.002))
    n.set(p, "Specular IOR Level", 0.45)
    return n.finish(p.outputs[0])


# --------------------------------------------------------------------------
# Parts
# --------------------------------------------------------------------------
HOOP_R = 0.034
CORD_R = 0.0088


def net_graph(rng, game=False, counts=None):
    """Knotted diamond mesh, narrowing in steps like a hand made bag, then
    relaxed under gravity so that it hangs instead of being a perfect cone."""
    counts = counts or ([32] * 6 + [20] * 4 + [10] * 3 if game else [48] * 8 + [32] * 6 + [16] * 3)
    rows = len(counts)
    pos, idx, row_of, start = [], [], [], 0
    for i, c in enumerate(counts):
        t = i / (rows - 1)
        r = 0.105 + (0.955 - 0.105) * (1 - t ** 1.75) ** 0.95
        z = -0.115 - 1.42 * (0.80 * t + 0.20 * t ** 0.6)
        a = (np.arange(c) + 0.5 * (i % 2)) / c * TAU
        pos.append(np.stack([r * np.cos(a), r * np.sin(a), np.full(c, z)], -1))
        idx.append((start, c, 0.5 * (i % 2)))
        row_of += [i] * c
        start += c
    pos, row_of = np.concatenate(pos), np.array(row_of)
    edges = set()
    for i in range(rows - 1):
        (s0, c0, o0), (s1, c1, o1) = idx[i], idx[i + 1]
        used = set()
        for k in range(c1):
            u = (k + o1) / c1 * c0 - o0
            lo = math.floor(u + 1e-6)
            for j in {lo % c0, (lo + 1) % c0}:
                edges.add((s0 + j, s1 + k))
                used.add(j)
        for j in set(range(c0)) - used:
            edges.add((s0 + j, s1 + round(((j + o0) / c0) * c1 - o1) % c1))
    e = np.array(sorted(edges))
    target = pos.copy()
    # Slight overall lean and folds, so that no two sides are alike.
    ang = np.arctan2(pos[:, 1], pos[:, 0])
    depth = np.clip(-pos[:, 2] / 1.54, 0, 1)
    fold = 1 + depth * (1 - depth) * (0.16 * np.sin(3 * ang + 0.6) + 0.10 * np.sin(5 * ang + 2.1))
    target[:, :2] *= fold[:, None]
    target[:, 0] += 0.05 * depth ** 2
    target += rng.normal(0, 0.006, target.shape) * (row_of > 0)[:, None]
    rest = np.linalg.norm(pos[e[:, 0]] - pos[e[:, 1]], axis=1) * rng.uniform(1.00, 1.07, len(e))
    free = row_of > 0
    p, prev = target.copy(), target.copy()
    cnt = np.zeros(len(p))
    np.add.at(cnt, e.ravel(), 1)
    for _ in range(500):
        vel = (p - prev) * 0.95
        prev = p.copy()
        p = p + (vel + np.array([0, 0, -0.0009]) + (target - p) * 0.010) * free[:, None]
        for _ in range(6):
            d = p[e[:, 1]] - p[e[:, 0]]
            ln = np.linalg.norm(d, axis=1)
            c = np.where(ln > rest, (ln - rest) / ln, 0)[:, None] * d * 0.5   # cords only pull
            acc = np.zeros_like(p)
            np.add.at(acc, e[:, 0], c)
            np.add.at(acc, e[:, 1], -c)
            p += acc / cnt[:, None] * 1.7 * free[:, None]
    return p, e, rest, row_of, idx


def cord_path(a, b, rest, rng, n):
    d = np.linalg.norm(b - a)
    sag = math.sqrt(max(0.0, 3 / 8 * d * max(0.0, rest - d))) * 0.8 + 0.0015
    s = np.linspace(0, 1, n)[:, None]
    side = rng.normal(0, 1, 3) * 0.0025
    return a + (b - a) * s + (np.array([0, 0, -sag]) + side) * 4 * s * (1 - s)


def knot_points(n=44):
    t = np.arange(n) / n * TAU
    k = np.stack([np.sin(t) + 2 * np.sin(2 * t), np.cos(t) - 2 * np.cos(2 * t), -1.1 * np.sin(3 * t)], -1)
    return k * 0.0066


def build_net(mats, game=False):
    rng = np.random.default_rng(SEED)
    p, e, rest, row_of, idx = net_graph(rng, game)
    mb = MeshBuilder()
    for (a, b), r in zip(e, rest):
        if game:
            sweep(mb, cord_path(p[a], p[b], r, rng, 2), CORD_R * 1.25, 4, cap=False)
        else:
            sweep(mb, cord_path(p[a], p[b], r, rng, 15), CORD_R * rng.uniform(0.94, 1.06), 12,
                  rope_pitch=0.054, phase=rng.uniform(0, TAU))
    # A knot at every crossing.
    kp = knot_points()
    centre = np.array([0.03, 0, -0.45])
    for i, q in enumerate(p):
        if game:
            r = 0.0215
            v = np.array([[r, 0, 0], [0, r, 0], [-r, 0, 0], [0, -r, 0], [0, 0, r], [0, 0, -r]]) + q
            mb.add_raw(v, [[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4], [1, 0, 5], [2, 1, 5], [3, 2, 5], [0, 3, 5]])
            continue
        nrm = Vector(q - centre).normalized()
        rot = np.array(nrm.to_track_quat("Z", "Y").to_matrix()
                       @ Matrix.Rotation(rng.choice([0, 1, 2]) * TAU / 3 + rng.normal(0, 0.25), 3, "Z"))
        sweep(mb, kp * rng.uniform(0.94, 1.08) @ rot.T + q, CORD_R * 0.92, 9, closed=True, rope_pitch=0.05, lobe=0.2)
    # Bottom: the last row is gathered on a drawstring with a stopper knot.
    s, c, _ = idx[-1]
    ring = p[s:s + c]
    mid = ring.mean(0)
    n = 24 if game else 160
    a = np.linspace(0, TAU, n, endpoint=False)
    src = np.arctan2(ring[:, 1] - mid[1], ring[:, 0] - mid[0]) % TAU
    o = np.argsort(src)
    xyz = np.stack([np.interp(a, src[o], ring[o][:, k], period=TAU) for k in range(3)], -1)
    sweep(mb, xyz, CORD_R * 1.25, 5 if game else 12, closed=True, rope_pitch=0 if game else 0.07)
    for k in range(c):        # closing web across the hole
        if k % 2 == 0:
            end = mid + np.array([0, 0, -0.045])
            sweep(mb, cord_path(ring[k], end, 0.11, rng, 2 if game else 14), CORD_R, 4 if game else 12,
                  rope_pitch=0 if game else 0.054, cap=False)
    if not game:
        sweep(mb, knot_points(80) * 2.0 + mid + [0, 0, -0.055], CORD_R * 1.7, 12, closed=True, rope_pitch=0.08)
        for dx, dy, ln in ((0.02, 0.01, 0.13), (-0.015, 0.02, 0.10)):
            t = np.linspace(0, 1, 30)[:, None]
            tail = mid + [0, 0, -0.06] + t * [dx, dy, -ln] + np.sin(t * 5) * [0.008, -0.006, 0]
            sweep(mb, tail, CORD_R * 1.15, 12, rope_pitch=0.06)
    # Loops that hang the bag from the hoop, plus a spiral lashing around it.
    top = p[idx[0][0]:idx[0][0] + idx[0][1]]
    for q in top:
        th = math.atan2(q[1], q[0])
        rad = np.array([math.cos(th), math.sin(th), 0])
        n = 8 if game else 44
        f = np.arange(n) / n * TAU
        rr = HOOP_R + CORD_R * 0.9
        x, z = rr * np.sin(f), rr * np.cos(f)
        low = np.clip(-np.cos(f), 0, 1) ** 4
        path = (1 - low[:, None]) * (rad[None] * (1 + x[:, None]) + np.array([0, 0, 1]) * z[:, None]) + low[:, None] * q
        path += np.cross(rad, [0, 0, 1]) * (np.sin(f) * 0.006)[:, None]
        sweep(mb, path, CORD_R, 4 if game else 10, closed=True, rope_pitch=0 if game else 0.054)
    if not game:
        turns, n = 48, 48 * 30
        f = np.arange(n) / n * TAU
        rr = HOOP_R + CORD_R * 0.7
        path = np.stack([(1 + rr * np.cos(turns * f)) * np.cos(f), (1 + rr * np.cos(turns * f)) * np.sin(f),
                         rr * np.sin(turns * f)], -1)
        sweep(mb, path, CORD_R * 0.75, 8, closed=True, rope_pitch=0.05)
    return mb.build("Net", mats["rope"])


def build_hoop(mats, game=False):
    mb = MeshBuilder()
    n = 72 if game else 256
    a = np.arange(n) / n * TAU
    sweep(mb, np.stack([np.cos(a), np.sin(a), 0 * a], -1), HOOP_R, 8 if game else 24, closed=True)
    return mb.build("Hoop", mats["hoop"])


def icicle(mb, base, length, r0, rng, sides=14, rings=40):
    s = np.linspace(0, 1, rings)
    r = r0 * (1 - s) ** 0.72 * (1 + 0.07 * np.sin(s * length * 190 + rng.uniform(0, 6)) * (1 - s)) + 0.0022
    r = r * (1 + 0.9 * np.exp(-s * length / 0.018))        # flares into the hoop
    bend = rng.normal(0, 0.035, 2) * length
    path = np.stack([base[0] + bend[0] * s ** 2, base[1] + bend[1] * s ** 2, base[2] - s * length], -1)
    sweep(mb, path, r, sides, cap=True)


def build_ring_ice(mats, game=False):
    rng = np.random.default_rng(SEED + 1)
    mb = MeshBuilder()
    n, m = (96, 10) if game else (840, 44)
    th, ph = np.arange(n) / n * TAU, np.arange(m) / m * TAU
    pts = np.zeros((n, m, 3))
    for i, t in enumerate(th):
        off = abs((t + math.pi) % TAU - math.pi)           # distance to the handle
        gate = smoothstep(0.15, 0.27, off)
        for j, f in enumerate(ph):
            d = Vector((math.cos(t) * (1 + 0.07 * math.cos(f)), math.sin(t) * (1 + 0.07 * math.cos(f)), 0.07 * math.sin(f)))
            r = 0.078 + 0.020 * fbm(d, 3.2, 3) + 0.0100 * fbm(d + Vector((9, 0, 0)), 14, 4)
            r += 0.014 * max(0, -math.sin(f)) ** 2
            r = 0.020 + (r - 0.020) * gate
            pts[i, j] = ((1 + r * math.cos(f)) * math.cos(t), (1 + r * math.cos(f)) * math.sin(t), r * math.sin(f))
    mb.add_grid(pts, close_v=True, uv_scale=(1, 14))
    # Icicles in uneven clumps; the longest ones sit beside the handle.
    count = 0
    for c, spread, k, big in ((0.36, 0.10, 4, 0.46), (-0.42, 0.13, 6, 0.44), (1.25, 0.22, 5, 0.28), (2.2, 0.2, 6, 0.34),
                              (3.2, 0.3, 7, 0.30), (4.05, 0.24, 8, 0.40), (4.95, 0.22, 7, 0.32), (5.5, 0.12, 4, 0.24)):
        for q in range(k):
            t = c + rng.normal(0, spread)
            if abs((t + math.pi) % TAU - math.pi) < 0.29:
                continue
            ln = big * (1.0 if q == 0 else rng.uniform(0.22, 0.7))
            rad = 1.01 + rng.uniform(0.0, 0.045)
            icicle(mb, (rad * math.cos(t), rad * math.sin(t), -0.05), ln, 0.015 + 0.042 * ln + rng.uniform(0, 0.004),
                   rng, 6 if game else 14, 7 if game else 40)
            count += 1
    ob = mb.build("Ice", mats["ice"])
    if not game:
        fuse(ob, 0.0052, 3)
        ob.data.materials.clear()
        ob.data.materials.append(mats["ice"])
    return ob


def snowflake_mesh(seed, size, game=False):
    """Stellar dendrite: six equal arms with side branches at 60 degrees."""
    rng = random.Random(seed)
    mb = MeshBuilder()

    def blade(p0, p1, w, h, tip=0.25):
        p0, p1 = np.array(p0, float), np.array(p1, float)
        d = p1 - p0
        d /= np.linalg.norm(d)
        nrm = np.array([0, 0, 1.0])
        side = np.cross(nrm, d)
        rows = []
        for s, k in ((0, 1.0), (1.0, tip * 1.8)) if game else ((0, 1.0), (0.45, 0.92), (0.82, 0.80), (1.0, tip)):
            c = p0 + (p1 - p0) * s
            ww, hh = w * k, h * (0.55 + 0.45 * k)
            rows.append([c + side * ww, c + side * ww * 0.35 + nrm * hh, c - side * ww * 0.35 + nrm * hh,
                         c - side * ww, c - side * ww * 0.35 - nrm * hh, c + side * ww * 0.35 - nrm * hh])
        mb.add_grid(np.array(rows), cap=True)

    levels = [(s, rng.uniform(0.7, 1.1)) for s in ((0.40, 0.68) if game else (0.27, 0.42, 0.57, 0.71, 0.84))]
    lens = [0.30, 0.20] if game else [0.16, 0.30, 0.27, 0.19, 0.10]
    for arm in range(6):
        a = arm * math.pi / 3
        d = np.array([math.cos(a), math.sin(a), 0])
        blade(d * 0.02, d, 0.046, 0.036, 0.3)
        for (s, j), ln in zip(levels, lens):
            for sg in (-1, 1):
                b = a + sg * math.pi / 3
                e = np.array([math.cos(b), math.sin(b), 0])
                blade(d * s, d * s + e * ln * j, 0.031, 0.026, 0.35)
                if not game and ln > 0.2:       # tertiary branches
                    q = d * s + e * ln * j * 0.55
                    blade(q, q + d * ln * 0.36, 0.020, 0.019, 0.4)
    # Hexagonal core plate with a raised rim.
    for rad, h in ((0.17, 0.028), (0.10, 0.045)):
        a = np.arange(6) * math.pi / 3 + math.pi / 6
        ring = np.stack([rad * np.cos(a), rad * np.sin(a), 0 * a], -1)
        mb.add_grid(np.stack([ring * 0.93 - [0, 0, h], ring, ring * 0.93 + [0, 0, h]]), cap=True)
    ob = mb.build(f"Snowflake {seed}", sharp=None if not game else 30)
    if not game:
        fuse(ob, 0.0105, 1)
    ob.data.transform(Matrix.Scale(size, 4))
    return ob


# (hoop angle, size, tilt) then the cluster on the socket.
RIM_FLAKES = [(4.02, 0.20, 0.35), (2.05, 0.19, 0.5), (3.05, 0.16, 0.3), (5.15, 0.22, 0.42), (1.2, 0.14, 0.4)]
SOCKET_FLAKES = [((0.20, -0.03, 0.17), 0.20, (0.55, 0.15, 0.2)), ((0.40, 0.05, 0.175), 0.17, (0.35, -0.35, 0.9)),
                 ((0.07, 0.07, 0.14), 0.13, (0.7, 0.4, 1.4)), ((0.33, -0.085, 0.10), 0.105, (1.05, 0.2, 0.5))]


def build_snowflakes(mats, handle, game=False):
    out = []
    for i, (t, size, tilt) in enumerate(RIM_FLAKES):
        ob = snowflake_mesh(20 + i, size, game)
        ob.data.materials.append(mats["crystal"])
        # Leaning outwards, one arm frozen into the hoop.
        nrm = Vector((math.cos(t) * math.cos(tilt), math.sin(t) * math.cos(tilt), math.sin(tilt) + 0.35)).normalized()
        up = (Vector((0, 0, 1)) - nrm * nrm.z).normalized()
        rot = Matrix((up, nrm.cross(up), nrm)).transposed()
        ob.rotation_euler = (rot @ Matrix.Rotation(0.12 * (i - 2), 3, "Z")).to_euler()
        ob.location = Vector((math.cos(t) * 1.01, math.sin(t) * 1.01, 0.03)) + up * size * 0.86
        out.append(ob)
    for i, (loc, size, rot) in enumerate(SOCKET_FLAKES):
        ob = snowflake_mesh(40 + i, size, game)
        ob.data.materials.append(mats["crystal"])
        ob.location, ob.rotation_euler, ob.parent = loc, Euler(rot), handle
        out.append(ob)
    return out


def hexr(a, flat):
    k = (a + math.pi / 6) % (math.pi / 3) - math.pi / 6
    return flat / np.cos(k)


def build_handle(mats, game=False):
    root = bpy.data.objects.new("Handle", None)
    root.empty_display_size = 0.1
    root.location, root.rotation_euler = (1, 0, 0), (0, -HANDLE_TILT, 0)
    bpy.context.scene.collection.objects.link(root)
    sd = 20 if game else 96
    sg = 1 if game else 5
    parts = []

    def part(name, mat, pts, mod=None, subdiv=0.0, sides=sd):
        mb = MeshBuilder()
        lathe(mb, pts, sides, sg, mod if not game else None, 0 if game else subdiv)
        ob = mb.build(name, mats[mat], root, sharp=38)
        parts.append(ob)
        return ob

    # Tee that the hoop runs through.
    mb = MeshBuilder()
    prof = round_profile([(-0.185, 0.0, 0), (-0.185, 0.058, 0.010), (-0.150, 0.058, 0.004), (-0.146, 0.052, 0.003),
                          (-0.136, 0.052, 0.003), (-0.132, 0.062, 0.006), (0.132, 0.062, 0.006), (0.136, 0.052, 0.003),
                          (0.146, 0.052, 0.003), (0.150, 0.058, 0.004), (0.185, 0.058, 0.010), (0.185, 0.0, 0)], sg)
    extra = [prof[0]]
    for a, b in zip(prof[:-1], prof[1:]):
        k = max(1, int(abs(b[0] - a[0]) / (0.06 if game else 0.012)))
        extra += [a + (b - a) * (q + 1) / k for q in range(k)]
    prof = np.array(extra)
    a = np.arange(sd) / sd * TAU
    t, r = prof[:, 0:1], prof[:, 1:2]
    rad = 1 + r * np.cos(a)
    pts = np.stack([rad * np.cos(t), rad * np.sin(t), r * np.sin(a)], -1)
    mb.add_grid(pts, uv_scale=(4, 4))
    tee = mb.build("Tee", mats["blue"], sharp=38)
    parts.append(tee)

    part("Socket", "blue", [(0.0, 0.0, 0), (0.0, 0.050, 0), (0.045, 0.052, 0.01), (0.065, 0.082, 0.010),
                            (0.115, 0.082, 0.008), (0.125, 0.070, 0.004), (0.225, 0.070, 0.003), (0.229, 0.064, 0.002),
                            (0.239, 0.064, 0.002), (0.243, 0.070, 0.003), (0.253, 0.070, 0.003), (0.257, 0.064, 0.002),
                            (0.267, 0.064, 0.002), (0.271, 0.070, 0.003), (0.335, 0.070, 0.004), (0.340, 0.050, 0)])

    def flutes(x, a, r):
        k = smoothstep(0.352, 0.366, x) * (1 - smoothstep(0.470, 0.484, x))
        return r * (1 - 0.085 * k * np.clip(np.cos(14 * a) * 1.6 - 0.3, 0, 1) * (r > 0.075))

    part("Lock nut", "blue_dark", [(0.338, 0.045, 0), (0.338, 0.088, 0.008), (0.500, 0.088, 0.012), (0.535, 0.062, 0.006),
                                   (0.548, 0.060, 0.004), (0.548, 0.044, 0)], flutes, 0.006, 20 if game else 224)
    part("Shaft", "alu", [(0.30, 0.0455, 0), (0.86, 0.0455, 0.0), (0.866, 0.0455, 0.003), (0.868, 0.0400, 0), (1.32, 0.0400, 0)],
         subdiv=0.04)
    part("Shaft clip", "blue_dark", [(0.800, 0.045, 0), (0.800, 0.0535, 0.004), (0.862, 0.0535, 0.004), (0.876, 0.047, 0.003),
                                     (0.884, 0.046, 0.003), (0.884, 0.039, 0)])

    def knurl(x, a, r):
        k = smoothstep(1.325, 1.350, x) * (1 - smoothstep(1.800, 1.825, x))
        u, v = 15 * a + x * 105, 15 * a - x * 105
        diamond = np.minimum(np.abs(np.sin(u / 1.0)), np.abs(np.sin(v / 1.0)))
        return r - 0.0060 * k * (1 - smoothstep(0.10, 0.42, diamond))

    part("Grip", "grip", [(1.215, 0.039, 0), (1.215, 0.066, 0.008), (1.250, 0.080, 0.012), (1.290, 0.080, 0.012),
                          (1.312, 0.071, 0.008), (1.42, 0.0745, 0.05), (1.58, 0.079, 0.07), (1.74, 0.0745, 0.05),
                          (1.838, 0.071, 0.008), (1.850, 0.078, 0.006), (1.885, 0.078, 0.005), (1.885, 0.050, 0)],
         knurl, 0.0032, 20 if game else 288)
    part("End cap", "cap", [(1.880, 0.04, 0), (1.880, 0.074, 0.004), (1.935, 0.072, 0.012), (1.965, 0.050, 0.014), (1.972, 0.0, 0)])

    if not game:
        # Socket head screws that clamp the hoop.
        for x, ang in ((0.180, 1.05), (0.180, -1.75), (0.300, 1.05)):
            mb = MeshBuilder()
            aa = np.arange(48) / 48 * TAU
            rings = [(0.0, 0.0165, 0), (0.010, 0.0165, 0), (0.0125, 0.0150, 0), (0.0130, 0.0135, 0), (0.0130, 0.0092, 1),
                     (0.0122, 0.0086, 1), (0.0040, 0.0086, 1), (0.0040, 0.0001, 0)]
            pts = np.stack([np.stack([np.full(48, h), (hexr(aa, rr) if hx else np.full(48, rr)) * np.cos(aa),
                                      (hexr(aa, rr) if hx else np.full(48, rr)) * np.sin(aa)], -1) for h, rr, hx in rings])
            mb.add_grid(pts)
            ob = mb.build("Screw", mats["steel"], root, sharp=30)
            out = Vector((0, math.cos(ang), math.sin(ang)))
            ob.rotation_euler = out.to_track_quat("X", "Z").to_euler()
            ob.location = Vector((x, 0, 0)) + out * 0.066
            parts.append(ob)
        # Wrist lanyard through a steel eye at the end of the handle.
        inv = Matrix.Rotation(HANDLE_TILT, 3, "Y")          # world down in handle space
        down = np.array(inv @ Vector((0, 0, -1)))
        mb = MeshBuilder()
        aa = np.arange(48) / 48 * TAU
        sweep(mb, np.stack([1.985 + 0.024 * np.cos(aa), 0 * aa, 0.024 * np.sin(aa)], -1), 0.0055, 14, closed=True)
        parts.append(mb.build("Lanyard eye", mats["steel"], root))
        mb = MeshBuilder()
        t = np.linspace(0, 1, 260)
        start = np.array([2.004, 0, -0.012])
        ln = 0.50
        w = 0.075 * np.sin(math.pi * np.clip((t * 1.0), 0, 1) * 2) * np.abs(np.sin(math.pi * t)) ** 0.5
        dep = ln * np.sin(math.pi * t) ** 0.85
        path = start + down * dep[:, None] + np.array([0.92, -0.39, 0]) * w[:, None] + np.array([0.03, 0, 0]) * np.sin(5 * t)[:, None]
        sweep(mb, path, 0.0098, 14, rope_pitch=0.055)
        parts.append(mb.build("Lanyard", mats["lanyard"], root))
        mb = MeshBuilder()
        sweep(mb, knot_points(70) * 1.5 + start + down * 0.135 + [0.02, 0, 0], 0.0125, 12, closed=True, rope_pitch=0.07)
        parts.append(mb.build("Lanyard knot", mats["lanyard"], root))
    return root, parts


def build_hoarfrost(mats, sources):
    """Thousands of tiny needles, grown in patches where rime would settle."""
    rng = np.random.default_rng(SEED + 3)
    dg = bpy.context.evaluated_depsgraph_get()
    V, F, n = [], [], 0
    for ob, count, ln, up_min in sources:
        me = ob.data
        me.calc_loop_triangles()
        co = np.zeros(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        mw = np.array(ob.evaluated_get(dg).matrix_world)
        co = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
        tri = np.zeros(len(me.loop_triangles) * 3, np.int32)
        me.loop_triangles.foreach_get("vertices", tri)
        tri = tri.reshape(-1, 3)
        a, b, c = co[tri[:, 0]], co[tri[:, 1]], co[tri[:, 2]]
        nr = np.cross(b - a, c - a)
        area = np.linalg.norm(nr, axis=1)
        nr /= area[:, None] + 1e-12
        w = area * np.clip((nr[:, 2] - up_min) / (1 - up_min), 0, 1)
        pick = rng.choice(len(tri), count, p=w / w.sum())
        u, v = rng.random((2, count))
        flip = u + v > 1
        u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
        pt = a[pick] + (b - a)[pick] * u[:, None] + (c - a)[pick] * v[:, None]
        for q, m in zip(pt, nr[pick]):
            patch = fbm(q, 7.0, 3)
            if patch < rng.uniform(0.0, 0.30):
                continue
            d = m + rng.normal(0, 0.42, 3)
            d /= np.linalg.norm(d)
            h = ln * rng.uniform(0.35, 1.0) * (0.7 + patch)
            s = np.cross(d, [0.3, 0.8, 0.52])
            s /= np.linalg.norm(s)
            o = np.cross(d, s)
            wd = h * 0.085 + 0.0007
            base = q - d * 0.002
            V += [base + s * wd, base - s * wd * 0.5 + o * wd * 0.87, base - s * wd * 0.5 - o * wd * 0.87,
                  base + d * h]
            F += [[n, n + 1, n + 3], [n + 1, n + 2, n + 3], [n + 2, n, n + 3]]
            n += 4
    mb = MeshBuilder()
    mb.add_raw(V, F)
    return mb.build("Hoarfrost", mats["hoar"])


# --------------------------------------------------------------------------
# Game version: light meshes with small tiling PBR textures
# --------------------------------------------------------------------------
def tile_noise(size, lo, hi, seed, slope=1.6):
    """Seamless noise in 0..1, built in frequency space."""
    rng = np.random.default_rng(seed)
    fx, fy = np.meshgrid(np.fft.fftfreq(size) * size, np.fft.fftfreq(size) * size)
    f = np.hypot(fx, fy)
    amp = np.where((f >= lo) & (f <= hi), 1 / np.maximum(f, 1) ** slope, 0)
    n = np.fft.ifft2(amp * np.exp(1j * rng.uniform(0, TAU, (size, size)))).real
    return (np.clip(n / n.std() / 5 + 0.5, 0, 1)).astype(np.float32)


def normal_map(h, strength):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength
    n = np.stack([-dx, -dy, np.ones_like(h)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True) * 0.5 + 0.5


def lerp3(a, b, k):
    return np.asarray(a)[None, None] * (1 - k[..., None]) + np.asarray(b)[None, None] * k[..., None]


def game_textures(size=512):
    """name -> (sRGB colour, normal, roughness, metalness)."""
    v, u = np.meshgrid(np.arange(size) / size, np.arange(size) / size, indexing="ij")
    big, mid, fine = tile_noise(size, 2, 40, 1), tile_noise(size, 5, 90, 2), tile_noise(size, 40, 240, 3, 0.7)
    white = (0.93, 0.97, 1.0)
    out = {}
    strands = np.abs(np.sin(math.pi * (3 * u + v))) ** 0.6
    fr = smoothstep(0.52, 0.72, mid)
    c = lerp3((0.58, 0.63, 0.68), (0.88, 0.91, 0.94), strands * (0.75 + 0.5 * (fine - 0.5)))
    out["rope"] = (lerp3((0, 0, 0), (1, 1, 1), fr * 0) + c * (1 - fr[..., None] * 0.7) + np.array(white) * fr[..., None] * 0.7,
                   normal_map(strands * 0.9 + fine * 0.25, 9), 0.75 + 0.1 * fr, 0 * u)
    veins = np.clip(1 - np.abs(mid - 0.5) * 34, 0, 1) * 0.55
    fr = np.clip(smoothstep(0.55, 0.78, big) + veins, 0, 1)
    c = lerp3((0.33, 0.74, 0.83), (0.60, 0.90, 0.95), big)
    out["ice"] = (c * (1 - fr[..., None]) + np.array(white) * fr[..., None], normal_map(big * 2 + fine * 0.22, 7),
                  0.10 + 0.5 * fr, 0 * u)
    lathe_marks = np.repeat(tile_noise(size, 20, 240, 5, 0.3)[:, :1], size, 1)
    for name, col, m, rg, lo in (("blue", (0.06, 0.29, 0.62), 0.6, 0.30, 0.64), ("blue_dark", (0.05, 0.18, 0.42), 0.55, 0.36, 0.72),
                                 ("hoop", (0.25, 0.55, 0.65), 0.7, 0.32, 0.72), ("alu", (0.76, 0.78, 0.80), 0.85, 0.28, 0.80)):
        fr = smoothstep(lo, lo + 0.10, mid * 0.6 + big * 0.4)
        base = np.asarray(col)[None, None] * (0.92 + 0.16 * lathe_marks[..., None])
        out[name] = (base * (1 - fr[..., None]) + np.array(white) * fr[..., None],
                     normal_map(lathe_marks * 0.10 + fr * 0.8 + fr * fine * 0.8, 5), rg + 0.45 * fr + 0.08 * lathe_marks, m * (1 - fr))
    a, b = np.abs(np.sin(math.pi * 8 * (u + v))), np.abs(np.sin(math.pi * 8 * (u - v)))
    k = smoothstep(0.10, 0.45, np.minimum(a, b))
    out["grip"] = (lerp3((0.07, 0.13, 0.25), (0.15, 0.26, 0.46), k * (0.8 + 0.4 * (mid - 0.5))), normal_map(k + fine * 0.12, 8), 0.68 - 0.1 * k, 0 * u)
    out["cap"] = (lerp3((0.07, 0.08, 0.11), (0.12, 0.14, 0.18), mid), normal_map(fine, 1.5), 0.55 + 0.1 * mid, 0 * u)
    fr = smoothstep(0.35, 0.65, big)
    out["crystal"] = (lerp3((0.78, 0.92, 0.98), (0.98, 1, 1), fr), normal_map(big + fine * 0.2, 4), 0.15 + 0.35 * fr, 0 * u)
    return out


def make_game_materials(folder):
    os.makedirs(folder, exist_ok=True)
    mats = {}

    def image(name, px, data):
        im = bpy.data.images.new(name, px.shape[1], px.shape[0], alpha=False)
        if data:
            im.colorspace_settings.name = "Non-Color"
        rgba = np.ones((*px.shape[:2], 4), np.float32)
        rgba[..., :3] = np.clip(px, 0, 1)
        im.pixels.foreach_set(rgba.ravel())
        im.filepath_raw, im.file_format = os.path.join(folder, name + ".png"), "PNG"
        im.save()
        return im

    for name, (col, nrm, rough, metal) in game_textures().items():
        n = Nodes("IceNet_" + name)
        maps = {"Color": (col, False), "Normal": (nrm, True),
                "MetalRough": (np.stack([np.ones_like(rough), np.broadcast_to(rough, col.shape[:2]), metal], -1), True)}
        t = {k: n.new("TexImage", {"image": image(f"{name}_{k}", px, d)}) for k, (px, d) in maps.items()}
        sep = n.new("SeparateColor", Color=t["MetalRough"].outputs[0])
        nm = n.new("NormalMap", Color=t["Normal"].outputs[0])
        p = n.new("BsdfPrincipled", Base_Color=t["Color"].outputs[0], Roughness=sep.outputs[1], Metallic=sep.outputs[2],
                  Normal=nm.outputs[0])
        mats[name] = n.finish(p.outputs[0])
    return mats


def build_game_model(out):
    mats = make_game_materials(os.path.join(out, "textures"))
    root = bpy.data.objects.new("IceNet", None)
    bpy.context.scene.collection.objects.link(root)
    net, hoop, ice = build_net(mats, True), build_hoop(mats, True), build_ring_ice(mats, True)
    handle, parts = build_handle(mats, True)
    bpy.context.view_layer.update()
    flakes = build_snowflakes(mats, handle, True)
    for o in (net, hoop, ice, handle, *flakes):
        if o.parent is None:
            o.parent = root
    bpy.context.view_layer.update()
    # One mesh per material keeps the part count low inside the game.
    groups = {}
    for o in [net, hoop, ice, *flakes, *parts]:
        groups.setdefault(o.data.materials[0].name, []).append(o)
    for name, obs in groups.items():
        for o in obs:
            mw = o.matrix_world.copy()
            o.parent = None
            o.data.transform(mw)
            o.matrix_world = Matrix.Identity(4)
        if len(obs) > 1:
            with bpy.context.temp_override(active_object=obs[0], selected_editable_objects=obs):
                bpy.ops.object.join()
        obs[0].name = obs[0].data.name = name
        obs[0].parent = root
    bpy.data.objects.remove(handle)
    return root


# --------------------------------------------------------------------------
# Scene
# --------------------------------------------------------------------------
def make_materials():
    return {
        "ice": mat_ice(), "crystal": mat_crystal(), "hoar": mat_hoar(),
        "rope": mat_rope("Net cord", (0.52, 0.57, 0.62), (0.27, 0.31, 0.36)),
        "lanyard": mat_rope("Lanyard cord", (0.030, 0.085, 0.22), (0.012, 0.035, 0.11), frost=False),
        "hoop": mat_anodized("Hoop metal", (0.20, 0.32, 0.42), 0.34, (0.9, 1.3)),
        "blue": mat_anodized(), "blue_dark": mat_anodized("Anodized navy", (0.006, 0.030, 0.125), 0.36, (0.74, 0.96)),
        "alu": mat_aluminium(), "steel": mat_steel(),
        "grip": mat_rubber("Rubber grip", (0.008, 0.024, 0.075)), "cap": mat_rubber("Rubber cap", (0.006, 0.009, 0.018), 0.5),
    }


def build_model():
    mats = make_materials()
    root = bpy.data.objects.new("Ice Net", None)
    bpy.context.scene.collection.objects.link(root)
    net, hoop, ice = build_net(mats), build_hoop(mats), build_ring_ice(mats)
    handle, parts = build_handle(mats)
    bpy.context.view_layer.update()
    flakes = build_snowflakes(mats, handle)
    by = {o.name: o for o in parts}
    bpy.context.view_layer.update()
    hoar = build_hoarfrost(mats, [(ice, 6500, 0.024, 0.0), (by["Tee"], 1500, 0.020, 0.1), (by["Socket"], 2600, 0.020, 0.1),
                                  (by["Lock nut"], 1500, 0.016, 0.3), (by["Shaft"], 700, 0.012, 0.4)])
    for o in [net, hoop, ice, handle, hoar] + flakes + parts:
        if o.parent is None:
            o.parent = root
    return root


CAMERAS = {
    # name: (position, target, lens mm, f-stop, focus point, resolution)
    "hero": ((-1.95, -6.0, 3.15), (0.86, 0.0, -0.33), 59, 9.0, (0.6, -0.7, 0.0), (1800, 1200)),
    "socket": ((0.42, -2.35, 1.35), (1.12, 0.0, 0.05), 62, 16.0, (1.12, -0.05, 0.12), (1500, 1100)),
    "net": ((-0.9, -2.9, 0.35), (-0.05, -0.55, -0.42), 58, 14.0, (0.0, -0.9, -0.35), (1500, 1100)),
    "grip": ((1.55, -2.5, 1.15), (2.55, 0.0, 0.20), 60, 14.0, (2.5, -0.05, 0.25), (1500, 1100)),
}


def area(name, loc, target, size, power, color):
    d = bpy.data.lights.new(name, "AREA")
    d.shape, d.size, d.size_y, d.energy, d.color = "RECTANGLE", size[0], size[1], power, color
    ob = bpy.data.objects.new(name, d)
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(ob)


def build_studio():
    sc = bpy.context.scene
    # Seamless backdrop in the blue of the original picture.
    mb = MeshBuilder()
    prof = [(-9, -2.15), (3.2, -2.15)] + [(3.2 + 2.2 * math.sin(a), -2.15 + 2.2 * (1 - math.cos(a)))
                                         for a in np.linspace(0.05, math.pi / 2, 24)] + [(5.4, 12)]
    turn = Matrix.Rotation(math.radians(-25), 3, "Z")
    rows = [[np.array(turn @ Vector((x, y, z))) for x in (-16, 16)] for y, z in prof]
    mb.add_grid(np.array(rows), close_u=False)
    n = Nodes("Backdrop")
    p = n.new("BsdfPrincipled", Base_Color=(0.085, 0.215, 0.36, 1), Roughness=0.6)
    mb.build("Backdrop", n.finish(p.outputs[0]))
    c = (0.7, 0, -0.1)
    area("Key", (-3.2, -3.4, 5.2), c, (2.0, 2.0), 460, (1.0, 0.965, 0.92))
    area("Fill", (4.6, -4.4, 1.6), c, (3.5, 3.0), 55, (0.80, 0.90, 1.0))
    area("Rim", (2.4, 4.2, 3.4), c, (3.6, 1.0), 620, (0.86, 0.94, 1.0))
    area("Rim low", (-3.6, 2.8, 0.6), c, (0.8, 2.6), 260, (0.75, 0.90, 1.0))
    w = bpy.data.worlds.new("Studio")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"] if "Background" in nt.nodes else nt.nodes.new("ShaderNodeBackground")
    path = os.path.join(bpy.utils.resource_path("LOCAL"), "datafiles", "studiolights", "world", "interior.exr")
    if os.path.exists(path):
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(path)
        env.image.pack()
        nt.links.new(env.outputs[0], bg.inputs[0])
    else:
        bg.inputs[0].default_value = (0.55, 0.68, 0.80, 1)
    bg.inputs[1].default_value = 0.28


def build_cameras():
    for name, (loc, target, lens, fstop, focus, _) in CAMERAS.items():
        d = bpy.data.cameras.new(name)
        d.lens = lens
        d.dof.use_dof = True
        d.dof.aperture_fstop = fstop / 10          # scene is ~4.4 x real size
        d.dof.focus_distance = (Vector(focus) - Vector(loc)).length
        ob = bpy.data.objects.new(f"Camera {name}", d)
        ob.location = loc
        ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        bpy.context.scene.collection.objects.link(ob)
    bpy.context.scene.camera = bpy.data.objects["Camera hero"]


def setup_render(samples):
    import addon_utils
    addon_utils.enable("cycles", default_set=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.device, cy.samples, cy.use_denoising, cy.denoiser = "CPU", samples, True, "OPENIMAGEDENOISE"
    cy.use_adaptive_sampling, cy.adaptive_threshold = True, 0.015
    cy.max_bounces, cy.transmission_bounces, cy.transparent_max_bounces, cy.diffuse_bounces = 14, 12, 12, 3
    cy.sample_clamp_indirect = 6
    cy.caustics_reflective = cy.caustics_refractive = False
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - High Contrast"
    sc.render.image_settings.file_format = "PNG"


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--render", nargs="*", default=[], choices=list(CAMERAS))
    ap.add_argument("--samples", type=int, default=200)
    ap.add_argument("--scale", type=int, default=100, help="render size in percent")
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--game", action="store_true", help="build the light version and export ice_net.glb")
    args = ap.parse_args(argv)
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    setup_render(args.samples)
    if args.game:
        build_game_model(out)
        bpy.ops.export_scene.gltf(filepath=os.path.join(out, "ice_net.glb"), export_format="GLB", export_apply=True)
        for o in bpy.context.scene.objects:
            if o.type == "MESH":
                o.data.calc_loop_triangles()
                print(f"  {o.name}: {len(o.data.loop_triangles)} triangles")
    else:
        build_model()
    build_studio()
    build_cameras()
    sc = bpy.context.scene
    tris = sum(len(p.vertices) - 2 for o in sc.objects if o.type == "MESH" for p in o.data.polygons)
    print(f"objects={len(sc.objects)} triangles={tris}")
    for name in args.render:
        sc.camera = bpy.data.objects[f"Camera {name}"]
        sc.render.resolution_x, sc.render.resolution_y = CAMERAS[name][5]
        sc.render.resolution_percentage = args.scale
        sc.render.filepath = os.path.join(out, f"{name}.png")
        bpy.ops.render.render(write_still=True)
    if args.save:
        sc.camera = bpy.data.objects["Camera hero"]
        sc.render.resolution_x, sc.render.resolution_y = CAMERAS["hero"][5]
        sc.render.resolution_percentage = 100
        sc.render.filepath = "//hero.png"
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "ice_net.blend"), compress=True)


if __name__ == "__main__":
    main()
