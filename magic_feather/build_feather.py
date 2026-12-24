"""
Magic feather: the item that pays for the enchantments. Low poly, from code.

    pip install bpy
    python build_feather.py --out out                       # .glb + .blend
    python build_feather.py --out out --render hero icon

About 2.5 studs tall, quill down (-Z), front to -Y, origin at the middle.
Meshes: Feather (textured) and Glow (gems and marks, meant for Neon).
"""
import argparse
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", d) for d in ("enchant_table", "canoe", "ice_net")]
import build_enchant_table as et
import build_canoe as kit
import build_ice_net as base

# Lower half of the atlas: small rows. Upper half: the vane, root to tip.
kit.MISC = {"gold": ((0.62, 0.38, 0.10), (1.00, 0.84, 0.40)), "down": ((0.74, 0.72, 0.98), (1.00, 1.00, 1.00))}
kit.ROWS, kit.SWATCH = ["misc", "gold", "-", "-", "v", "v", "v", "v"], list(kit.MISC)
VANE = [(0.00, (0.30, 0.10, 0.58)), (0.32, (0.40, 0.22, 0.86)), (0.62, (0.13, 0.42, 0.93)), (0.86, (0.22, 0.80, 0.98)), (1.00, (0.80, 0.98, 1.00))]
GLOW = (0.45, 0.92, 1.0)

SHIFT = np.array([-0.05, -0.02, -0.66])          # puts the origin at the middle
FRONT = np.array([0, -1.0, 0])
BARBS, SLANT, TIP = 9, 0.17, 1.19


def atlas(folder):
    size, h = kit.TEX, kit.ROW_H
    px = np.ones((size, size, 4), np.float32)
    y = (np.arange(h) + 0.5) / h
    w = size // len(kit.SWATCH)
    for k, (lo, hi) in enumerate(kit.MISC.values()):
        px[:h, k * w:(k + 1) * w, :3] = (np.array(lo) + (np.array(hi) - lo) * y[:, None])[:, None]
    px[h:4 * h, :, :3] = np.array((0.93, 0.67, 0.22)) * (0.72 + 0.50 * np.sin(np.tile(y, 3) * math.pi))[:, None, None]
    u, q = np.meshgrid((np.arange(size) + 0.5) / size, (np.arange(size // 2) + 0.5) / (size // 2))
    c = np.stack([np.interp(u, [t for t, _ in VANE], [col[i] for _, col in VANE]) for i in range(3)], -1)
    s = (u - 0.10 * q) * 46                       # fine lines that follow the barbs
    c *= (1 - 0.13 * (np.sin(s * math.tau) > 0.55) - 0.06 * (np.sin(s * 0.37 * math.tau) > 0.4))[..., None]
    c *= (0.80 + 0.26 * np.clip(q / 0.35, 0, 1))[..., None]
    c += 0.26 * np.clip((q - 0.86) / 0.12, 0, 1)[..., None]
    px[size // 2:, :, :3] = c
    px[..., :3] = np.clip(px[..., :3], 0, 1)
    im = bpy.data.images.new("MagicFeather_Color", size, size)
    im.pixels.foreach_set(px.ravel())
    im.filepath_raw, im.file_format = os.path.join(folder, "magic_feather_color.png"), "PNG"
    im.save()
    im.pack()
    return im


def spine(t):
    return np.array([0.36 * t * t - 0.10 * t, 0.20 * t * t, 1.66 * t]) + SHIFT


def side(t):
    d = spine(t + 0.01) - spine(t - 0.01)
    s = np.cross(d, FRONT)
    return s / np.linalg.norm(s)


def width(t, sd):
    return (0.43 if sd > 0 else 0.33) * math.sin(math.pi * min(0.985, max(0.02, 0.09 + 0.88 * t))) ** 0.62 * (1.06 - 0.16 * t)


def vane(t, q, sd, face=0.0, lift=0.0):
    """t along the shaft, q from the shaft (0) to the edge (1), face +1 front, -1 back."""
    w = width(t, sd) * q
    back = -0.42 * w * w
    slant = SLANT * (1 - 0.40 * float(base.smoothstep(0.45, 1.0, t)))
    thick = (0.018 * (1 - q) + 0.008) * (1 - 0.6 * min(1.0, t))
    return spine(t + slant * q) + side(t) * sd * w + FRONT * (back + face * (thick + lift))


def build_vane(m):
    uv = lambda t, q: (min(0.985, max(0.015, 0.02 + 0.84 * t + 0.12 * q)), 0.5 + 0.5 * min(0.97, max(0.02, q)))
    split = {1: {2: 0.035, 6: 0.030}, -1: {4: 0.035, 7: 0.022}}      # where the feather opens a little
    for sd in (1, -1):
        for i in range(BARBS):
            t0, t1 = i / BARBS, (i + 1) / BARBS
            gap = split[sd].get(i, 0.0)
            low = [(t0, 0.0), (t0, 0.50), (t0 + 0.012 + gap, 0.93)]
            top = [(t1, 0.0), (t1, 0.50), (t1 + 0.012, 1.05)]
            if i == BARBS - 1:                    # both sides end in one point
                top = [(TIP, 0.0)] * 3
            for face in (1, -1):
                for a in (0, 1):
                    c = [low[a], low[a + 1], top[a + 1], top[a]]
                    p, k = [vane(t, q, sd, face) for t, q in c], [uv(t, q) for t, q in c]
                    # Same diagonal in front and behind, so that no slit appears.
                    m.face([p[0], p[1], p[2]], [k[0], k[1], k[2]], FRONT * face)
                    m.face([p[0], p[2], p[3]], [k[0], k[2], k[3]], FRONT * face)
            mid = np.mean([vane(t, q, sd) for t, q in low + top], 0)
            for a, b in ((low[1], low[2]), (top[2], top[1]), (low[2], top[2])) + (((low[0], low[1]),) if i == 0 else ()):
                p = [vane(*a, sd, 1), vane(*b, sd, 1), vane(*b, sd, -1), vane(*a, sd, -1)]
                m.face(p, [uv(a[0], 0.9), uv(b[0], 0.97), uv(b[0], 0.97), uv(a[0], 0.9)], np.mean(p, 0) - mid)


def build(out):
    im = atlas(out)

    def material(name, rough, colour=None, glow=0.0):
        n = base.Nodes(name)
        lin = [c ** 2.2 for c in colour] + [1] if colour else n.new("TexImage", {"image": im}).outputs[0]
        p = n.new("BsdfPrincipled", Base_Color=lin, Roughness=rough, Metallic=0.0)
        if glow:
            n.set(p, "Emission Color", lin)
            n.set(p, "Emission Strength", glow)
        return n.finish(p.outputs[0])
    root = bpy.data.objects.new("MagicFeather", None)
    bpy.context.scene.collection.objects.link(root)
    m, g = kit.Mesh(), kit.Mesh()

    # Soft down where the vane begins.
    for sd in (1, -1):
        for ang, ln, z, d in ((8, 0.27, 0.02, 0.012), (-24, 0.23, -0.02, 0.030), (-52, 0.17, -0.05, 0.048)):
            r = math.radians(ang)
            et.feather(m, (0.02 * sd, z), r if sd > 0 else math.pi - r, ln, 0.060,
                       lambda x, zz, dd: np.array([x, -dd, zz]) + spine(0.0), FRONT, sw="down", depth=d - 0.03, thick=0.022, bend=0.05 * sd)
    build_vane(m)

    # Golden shaft that ends in a nib.
    ts = np.concatenate([[-0.415, -0.36, -0.24, -0.10], np.linspace(0.02, 0.98, 8), [1.08]])
    et.tube(m, [spine(t) for t in ts], np.interp(ts, [-0.415, -0.36, -0.2, 0.0, 0.6, 1.08], [0.002, 0.026, 0.042, 0.050, 0.034, 0.010]), 6, sw="gold")

    # Rings and gems, the same at the front and at the back.
    def frame(t):
        d = spine(t + 0.01) - spine(t - 0.01)
        return np.array(Vector(d).to_track_quat("Z", "Y").to_matrix())
    for t, r, h in ((-0.030, 0.088, 0.055), (-0.115, 0.070, 0.036)):
        ring = et.spin(m, [(r * 0.72, -h * 0.5), (r, -h * 0.25), (r, h * 0.25), (r * 0.72, h * 0.5)], 8, spine(t), sw="gold", tilt=frame(t))
        for e, s in ((0, -1), (-1, 1)):
            et.lid(m, ring[e], sw="gold", k=0.5, out=frame(t) @ np.array([0, 0, s]))
    up = np.array([0, 0, 1.0])
    for face in (1, -1):
        n = FRONT * face
        c = spine(0.045)
        for mesh, scale, z0, z1, flat in ((m, 1.38, 0.030, 0.078, False), (g, 1.0, 0.040, 0.122, True)):
            q = [c + n * z0 + (np.array([a, 0, 0]) + up * b) * scale for a, b in ((0.072, 0), (0, 0.105), (-0.072, 0), (0, -0.105))]
            for e in range(4):
                tri = [q[e], q[(e + 1) % 4], c + n * z1]
                mesh.face(tri, [(0, 0)] * 3 if flat else [kit.swatch_uv("gold", 0.35 + 0.18 * e)] * 3, n + (q[e] + q[(e + 1) % 4] - 2 * c) * 3)
                if not flat:                     # closed towards the shaft
                    m.face([q[e], q[(e + 1) % 4], c], [kit.swatch_uv("gold", 0.25)] * 3, (q[e] + q[(e + 1) % 4] - 2 * c) - n * 0.2)
        # Glowing marks that climb the vane.
        for sd in (1, -1):
            for t, s in ((0.20, 1.0), (0.36, 0.92), (0.52, 0.82), (0.67, 0.70), (0.80, 0.56)):
                c = vane(t, 0.50, sd, face, 0.010)
                along = vane(t, 0.65, sd, face) - vane(t, 0.35, sd, face)
                along /= np.linalg.norm(along)
                across = np.cross(n, along)
                g.face([c + along * 0.066 * s, c + across * 0.034 * s, c - along * 0.066 * s, c - across * 0.034 * s], [(0, 0)] * 4, n)
    return root, [m.build("Feather", material("Feather_Paint", 0.42), root, 30), g.build("Glow", material("Feather_Glow", 0.4, GLOW, 2.2), root, 1)]


# name: (camera distance, lens, lean to the side, turn, size in pixels)
VIEWS = {"hero": (8.0, 108, 26, -20, (1100, 1100)), "back": (8.0, 108, -26, 160, (1100, 1100)), "icon": (8.0, 122, 38, -14, (512, 512))}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--render", nargs="*", default=[], choices=list(VIEWS))
    ap.add_argument("--samples", type=int, default=24)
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
    bpy.ops.export_scene.gltf(filepath=os.path.join(out, "magic_feather.glb"), export_format="GLB")

    base.build_studio()
    sc = bpy.context.scene
    wall = bpy.data.objects["Backdrop"]
    wall.location.z = 0.35
    for name, loc, power in (("Key", (-3.0, -4.6, 4.0), 260), ("Fill", (4.2, -4.4, 0.8), 70), ("Rim", (2.0, 2.4, 3.2), 260), ("Rim low", (-3.4, 2.2, 1.0), 170)):
        o = bpy.data.objects[name]
        o.location, o.data.energy, o.visible_camera, o.visible_glossy = loc, power, False, False
        o.rotation_euler = (-Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    sc.collection.objects.link(cam)
    sc.camera = cam

    def view(name):
        dist, lens, lean, turn, (w, h) = VIEWS[name]
        cam.data.lens, cam.location = lens, (0, -dist, 0.9)
        cam.rotation_euler = (-cam.location).to_track_quat("-Z", "Y").to_euler()
        root.rotation_euler = (Matrix.Rotation(math.radians(lean), 3, "Y") @ Matrix.Rotation(math.radians(turn), 3, "Z")).to_euler()
        sc.render.resolution_x, sc.render.resolution_y = w, h
        icon = name == "icon"
        sc.view_settings.exposure = 0.45 if icon else 0.0
        wall.hide_render = sc.render.film_transparent = icon
        sc.render.image_settings.color_mode = "RGBA" if icon else "RGB"
        sc.render.resolution_percentage = 100 if icon else args.scale
    view("hero")
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "magic_feather.blend"), compress=True)
    for name in args.render:
        view(name)
        sc.render.filepath = os.path.join(out, f"feather_{name}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
