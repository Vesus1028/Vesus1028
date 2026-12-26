"""The sign before the hatching: the shell opens a little and an eye looks out. Colour and pupil tell the rarity.

    python build_hatchery.py --out out                             # writes hatchery.blend
    python eye_peek.py --out out --rarity secreto                  # the whole shot, 90 frames
    python eye_peek.py --out out --rarity mitico --crop            # only the close-up, only around the eye

The shot fits between frames 127 and 128 of the animation.
"""
import argparse
import math
import os

import bpy
import numpy as np
from mathutils import Vector

import build_hatchery as h
from build_hatchery import A, ss
from eye_table import BOX, HOLD, N

# iris near the pupil, iris outside, pupil size, pupil width (1 round, less = cat like)
EYES = {"raro": ((0.35, 0.85, 1.0), (0.02, 0.16, 0.95), 0.60, 1.0),
        "epico": ((0.72, 0.20, 1.0), (0.22, 0.0, 0.75), 0.56, 1.0),
        "lendario": ((1.0, 0.74, 0.02), (1.0, 0.40, 0.0), 0.42, 1.0),
        "mitico": ((1.0, 0.10, 0.03), (0.70, 0.0, 0.02), 0.56, 1.0),
        "secreto": ((0.03, 0.90, 0.90), (0.85, 0.04, 0.80), 0.54, 1.0)}
R = 0.185


def eye_material(name):
    c0, c1, pupil, wide = EYES[name]
    n = h.base.Nodes("PeekEye")
    o = n.new("SeparateXYZ", Vector=n.new("TexCoord").outputs["Object"])
    m = lambda op, a, b=0.0: n.new("Math", {"operation": op}, i0=a, i1=b).outputs[0]
    x, z = m("DIVIDE", o.outputs[0], R), m("DIVIDE", o.outputs[2], R)
    r = m("SQRT", m("ADD", m("MULTIPLY", x, x), m("MULTIPLY", z, z)))
    size = n.new("Value")
    size.name = "Pupil"
    size.outputs[0].default_value = pupil
    px = m("DIVIDE", x, wide)
    pr = m("SQRT", m("ADD", m("MULTIPLY", px, px), m("MULTIPLY", z, z)))
    d = n.new("VectorMath", {"operation": "NORMALIZE"}, i0=n.new("CombineXYZ", X=x, Z=z).outputs[0]).outputs[0]
    ray = n.new("CombineXYZ", X=n.new("SeparateXYZ", Vector=d).outputs[0], Y=m("MULTIPLY", r, 0.22), Z=n.new("SeparateXYZ", Vector=d).outputs[2]).outputs[0]
    fib = n.rng(n.noise(ray, 6, 2, 0.5), 0.30, 0.70, 0.78, 1.10)
    c = h.blend(n, n.rng(r, 0.52, 0.90, 0, 1), c0, c1)
    edge = n.rng(r, 0.76, 0.93, 1, 0.0)
    hole = n.rng(m("SUBTRACT", pr, size.outputs[0]), 0.0, 0.035, 0, 1)
    k = m("MULTIPLY", m("MULTIPLY", fib, edge), hole)
    c = h.blend(n, k, h.blend(n, hole, (0.006, 0.005, 0.020), tuple(v * 0.22 for v in c1)), c)
    front = n.rng(o.outputs[1], -0.02, 0.0, 1, 0)
    for cx, cz, rad in ((-0.27, 0.30, 0.185), (0.27, -0.24, 0.085), (0.08, 0.40, 0.045)):   # friendly sparkles
        q = m("SQRT", m("ADD", m("POWER", m("ABSOLUTE", m("SUBTRACT", x, cx)), 2.0), m("POWER", m("ABSOLUTE", m("SUBTRACT", z, cz)), 2.0)))
        dot = m("MULTIPLY", n.rng(q, rad - 0.02, rad + 0.01, 1, 0), front)
        c, k = h.blend(n, dot, c, (1.0, 1.0, 1.0)), m("MAXIMUM", k, m("MULTIPLY", dot, 2.2))
    p = n.new("BsdfPrincipled", Base_Color=c, Roughness=0.08)
    n.set(p, "Coat Weight", 1.0)
    n.set(p, "Coat Roughness", 0.02)
    n.set(p, "Emission Color", c)
    n.set(p, "Emission Strength", m("MULTIPLY", k, 0.50))
    return n.finish(p.outputs[0])


def still(idb):
    if idb and idb.animation_data:
        idb.animation_data_clear()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--rarity", default="secreto", choices=list(EYES))
    ap.add_argument("--crop", action="store_true")
    ap.add_argument("--only", nargs="*", type=int)
    ap.add_argument("--samples", type=int, default=6)
    args = ap.parse_args()
    out = os.path.abspath(args.out)
    bpy.ops.wm.open_mainfile(filepath=os.path.join(out, "hatchery.blend"))
    sc, ob, mt = bpy.context.scene, bpy.data.objects, bpy.data.materials
    sc.frame_set(128)
    egg, cam, tgt, core = ob["Egg"], ob["Camera"], ob["CameraTarget"], ob["EggLight"]
    shards = [o for o in ob if o.name.startswith("Shard")]
    # Freeze everything as it is in frame 128; only aurora and sparks keep moving
    held = {o: (o.location.copy(), o.rotation_euler.copy(), o.scale.copy()) for o in shards + [egg, cam, tgt, core, ob["Rays"]]}
    nodes = [mt[m].node_tree for m in ("EggCore", "Rays")]
    power = [t.nodes["Power"].outputs[0].default_value for t in nodes]
    lamps = {k: ob[k].data.energy for k in ("Key", "Fill", "Rim", "Front", "Egg.001")}
    for o in held:
        still(o)
        o.location, o.rotation_euler, o.scale = held[o]
    for t, p in zip(nodes, power):
        still(t)
        t.nodes["Power"].outputs[0].default_value = p
    for k, e in lamps.items():
        still(ob[k].data)
        ob[k].data.energy = e

    T = np.arange(N) / 24
    F = np.arange(128 - N, 128)                  # sparks run up to where the animation goes on

    # The upper part of the shell opens as a lid with a hinge at the back
    hinge = h.empty("Lid", (0, 0.40, 0.10), egg)
    for o in shards:
        if o.location.z + 0.10 * o.location.y > 0.10:
            o.location = o.location - hinge.location
            o.parent = hinge
    a = 5 * ss(0.62, 0.80, T) + 15 * ss(1.02, 1.28, T) + 1.6 * np.sin(T * 2.6) * ss(1.3, 1.6, T) * (1 - ss(3.0, 3.2, T))
    a = a * (1 - ss(3.22, 3.36, T)) + 0.5 * np.sin(T * 55) * (ss(0.55, 0.62, T) - ss(1.3, 1.45, T))
    key = h.key
    key(hinge, "rotation_euler", F, np.c_[-np.radians(np.maximum(a, 0)), 0 * T, 0 * T])
    jolt = ss(0.5, 0.62, T) * (1 - ss(1.3, 1.5, T)) + 1.6 * np.exp(-((T - 3.38) / 0.07) ** 2)
    l0, r0 = held[egg][0], held[egg][1]
    key(egg, "location", F, np.array(l0)[None] + np.c_[jolt * 0.006 * np.sin(T * 47), 0 * T, jolt * 0.006 * np.abs(np.sin(T * 31))])
    key(egg, "rotation_euler", F, np.array(r0)[None] + np.c_[jolt * 0.02 * np.sin(T * 26), jolt * 0.03 * np.sin(T * 23), 0 * T])

    # The chip in front of the eye slides down and out of the way
    chip = max((o for o in shards if o.parent == egg), key=lambda o: -o.location.y + 1.2 * o.location.z - 3 * abs(o.location.x))
    away = ss(1.06, 1.30, T) * (1 - ss(3.20, 3.34, T))
    key(chip, "location", F, np.array(chip.location)[None] + away[:, None] * A(0.0, -0.055, -0.120))
    key(chip, "rotation_euler", F, np.array(chip.rotation_euler)[None] + away[:, None] * A(0.16, 0.10, 0))

    # Head of the chick: plumage, eye and lids
    head = h.empty("PeekHead", (0, 0, 0), egg)
    pl = h.Geo()
    skin = A(0.16, 0.22, 0.75)
    b, c = np.linspace(0.02, 3.12, 18), np.arange(28) / 28 * h.TAU
    ball = lambda r: [[(r * math.sin(i) * math.cos(j), r * math.sin(i) * math.sin(j), r * math.cos(i)) for j in c] for i in b]
    pl.grid(np.array(ball(1.0)) * A(0.335, 0.30, 0.37) + A(0, 0.03, 0.04), skin, True)
    eye_c = A(0, -0.185, 0.195)
    for ring, (r, n, ln) in enumerate(((0.29, 34, 0.15), (0.245, 34, 0.13), (0.205, 34, 0.09), (0.175, 36, 0.055))):
        for i in range(n):
            t = (i + 0.5 * (ring % 2)) / n * h.TAU
            d = A(math.cos(t), 0, math.sin(t))
            y = -0.02 - 0.050 * ring
            col = h.mix(h.INDIGO, h.BLUE if ring < 3 else h.CYAN, h.rng.uniform(0.5, 0.95))
            pl.feather(eye_c + d * r + A(0, 0.115 + y, 0), d + A(0, 0.45, 0), A(0, -1, 0) + d * 0.4, ln, 0.040 - 0.006 * ring, col * 0.7, col, 0.15, 6, h.rng.uniform(-0.15, 0.15), h.mix(col, h.CYAN, 0.4))
    pl.build("PeekPlumage", mt["Feather"], head)
    look = h.empty("Look", eye_c, head)
    e = h.Geo()
    e.grid(ball(R), h.PALE, True)
    eye = e.build("PeekEye", eye_material(args.rarity), look)
    lids = []
    for s in (1, -1):
        g = h.Geo()
        bb = np.linspace(0.02, math.pi / 2, 12)
        P = [[(rr * math.sin(i) * math.cos(j), rr * math.sin(i) * math.sin(j), s * rr * math.cos(i)) for j in c] for rr, ii in ((R * 1.075, bb), (R * 1.02, bb[::-1])) for i in ii]
        g.grid(P, h.mix(h.BLUE, h.CYAN, 0.45), True)
        o = g.build(f"PeekLid{s}", mt["Skin"], head)
        o.location = eye_c
        lids.append((s, o))
    opened = ss(1.38, 1.60, T) * (1 - 1.0 * np.exp(-((T - 1.86) / 0.050) ** 2)) * (1 - np.exp(-((T - 2.86) / 0.055) ** 2)) * (1 - ss(3.08, 3.20, T))
    smile = ss(2.50, 2.72, T) * (1 - ss(3.02, 3.12, T))       # the lower lid rises as in a smile
    wide = 1 + 0.05 * ss(2.42, 2.55, T)
    for s, o in lids:
        ang = math.radians(56 if s > 0 else 40) * opened * wide - (0 if s > 0 else math.radians(17) * smile)
        key(o, "rotation_euler", F, np.c_[-s * ang, 0 * T, 0 * T])
    yaw = -0.24 * ss(1.60, 1.76, T) + 0.48 * ss(1.94, 2.14, T) - 0.24 * ss(2.30, 2.46, T)
    key(eye, "rotation_euler", F, np.c_[0.05 * ss(1.6, 1.7, T) - 0.10 * ss(2.36, 2.46, T), 0 * T, yaw])
    size = EYES[args.rarity][2]
    key(eye.data.materials[0].node_tree, 'nodes["Pupil"].outputs[0].default_value', F, size * (0.86 + 0.16 * ss(2.44, 2.74, T) + 0.015 * np.sin(T * 9)))
    key(head, "location", F, np.c_[0 * T, 0.10 * (1 - ss(1.1, 1.5, T)) + 0.08 * ss(3.1, 3.25, T), -0.03 * (1 - ss(1.1, 1.5, T)) + 0.004 * np.sin(T * 5)])
    lamp = bpy.data.lights.new("PeekLight", "POINT")
    lamp.color, lamp.shadow_soft_size = (1.0, 0.80, 0.55), 0.08
    lo = bpy.data.objects.new("PeekLight", lamp)
    sc.collection.objects.link(lo)
    lo.parent, lo.location, lo.visible_camera = egg, (0, -0.47, 0.17), False
    lo.visible_glossy = False
    key(lamp, "energy", F, 2.2 * opened)
    vis = np.where((T > 0.40) & (T < 3.42), 1.0, 1e-4)
    key(head, "scale", F, np.repeat(vis[:, None], 3, 1))

    # The light inside goes out, then comes back when the shell shuts
    dark = ss(0.0, 0.36, T) * (1 - ss(3.44, 3.72, T))
    key(core, "scale", F, np.repeat(np.where((T > 0.40) & (T < 3.42), 0.02, 1.0)[:, None], 3, 1))
    key(nodes[0], 'nodes["Power"].outputs[0].default_value', F, power[0] * (1 - dark) + 0.02)
    key(ob["Egg.001"].data, "energy", F, lamps["Egg.001"] * (1 - dark))
    for k in ("Key", "Fill"):
        key(ob[k].data, "energy", F, lamps[k] * (1 - 0.25 * dark))

    k = (ss(0.05, 1.05, T) * (1 - ss(3.22, 3.74, T)))[:, None]
    c0, t0 = np.array(held[cam][0]), np.array(held[tgt][0])
    key(cam, "location", F, c0 * (1 - k) + A(0.0, -2.75, 2.76) * k)
    key(tgt, "location", F, t0 * (1 - k) + A(0, 0, l0[2] + 0.17) * k)

    if args.crop:
        r = sc.render
        r.use_border, r.use_crop_to_border = True, False
        r.border_min_x, r.border_min_y, r.border_max_x, r.border_max_y = BOX
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 960, 540, 100
    sc.cycles.samples = args.samples
    folder = os.path.join(out, "eye_" + args.rarity)
    os.makedirs(folder, exist_ok=True)
    if args.rarity == "secreto" and not args.only:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "eye_peek.blend"), compress=True, copy=True)
    for i in args.only or (range(*HOLD) if args.crop else range(N)):
        p = os.path.join(folder, f"e_{i:04d}.png")
        if os.path.exists(p) and not args.only:
            continue
        sc.frame_set(int(F[i]))
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        print("frame", i, flush=True)


if __name__ == "__main__":
    main()
