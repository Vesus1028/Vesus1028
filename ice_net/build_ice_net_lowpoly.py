"""
Low poly ice net: few triangles, but smooth curves and clean colours.

    python build_ice_net_lowpoly.py --out out                 # .glb + .blend
    python build_ice_net_lowpoly.py --out out --render hero

4 meshes that share a single 64 px gradient palette, so it is very cheap
to draw. Same axes as build_ice_net.py.
"""
import argparse
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_ice_net as base
from build_ice_net import TAU, HANDLE_TILT, MeshBuilder, lathe, smoothstep, sweep

# column: (colour at the bottom of the gradient, colour at the top), sRGB
PALETTE = {
    "ice": ((0.16, 0.62, 0.80), (0.66, 0.95, 0.99)), "snow": ((0.70, 0.86, 0.96), (1.00, 1.00, 1.00)),
    "rope": ((0.50, 0.62, 0.74), (0.93, 0.97, 1.00)), "blue": ((0.05, 0.20, 0.55), (0.16, 0.48, 0.90)),
    "navy": ((0.03, 0.09, 0.27), (0.10, 0.24, 0.53)), "silver": ((0.50, 0.57, 0.66), (0.90, 0.94, 0.98)),
    "grip": ((0.05, 0.13, 0.32), (0.13, 0.29, 0.58)), "dark": ((0.03, 0.05, 0.12), (0.09, 0.13, 0.25)),
}
COLS = list(PALETTE)


def palette_image(folder):
    size = 64
    px = np.ones((size, size, 4), np.float32)
    w = size // len(COLS)
    k = np.linspace(0, 1, size)[:, None]
    for i, name in enumerate(COLS):
        lo, hi = map(np.array, PALETTE[name])
        px[:, i * w:(i + 1) * w, :3] = (lo * (1 - k) + hi * k)[:, None]
    im = bpy.data.images.new("IceNet_Palette", size, size)
    im.pixels.foreach_set(px.ravel())
    im.filepath_raw, im.file_format = os.path.join(folder, "ice_net_palette.png"), "PNG"
    im.save()
    im.pack()
    return im


def material(name, image, rough, metal=0.0):
    n = base.Nodes(name)
    t = n.new("TexImage", {"image": image})
    p = n.new("BsdfPrincipled", Base_Color=t.outputs[0], Roughness=rough, Metallic=metal)
    return n.finish(p.outputs[0])


def paint(ob, column, value):
    """Points every UV at one palette column. value(co, normal) -> 0..1."""
    me = ob.data
    u = (COLS.index(column) + 0.5) / len(COLS)
    val = [min(0.97, max(0.03, value(v.co, v.normal))) for v in me.vertices]
    me.uv_layers[0].data.foreach_set("uv", [c for l in me.loops for c in (u, val[l.vertex_index])])
    return ob


# --------------------------------------------------------------------------
def build_net():
    rng = np.random.default_rng(3)
    p, e, rest, row_of, idx = base.net_graph(rng, counts=[20] * 5 + [12] * 3 + [6] * 2)
    mb = MeshBuilder()
    cr = 0.0165
    for (a, b), r in zip(e, rest):
        sweep(mb, base.cord_path(p[a], p[b], r * 1.012, rng, 3), cr, 3, cap=False)
    for q in p[row_of > 0]:
        r = 0.027
        v = np.array([[r, 0, 0], [0, r, 0], [-r, 0, 0], [0, -r, 0], [0, 0, r], [0, 0, -r]]) + q
        mb.add_raw(v, [[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4], [1, 0, 5], [2, 1, 5], [3, 2, 5], [0, 3, 5]])
    s, c, _ = idx[-1]
    ring = p[s:s + c]
    knot = ring.mean(0) + np.array([0, 0, -0.075])
    for q in ring:
        sweep(mb, np.array([q, knot]), cr, 3, cap=False)
    # Little teardrop that ties the bag shut.
    prof = [(-0.035, 0.0, 0), (-0.015, 0.032, 0), (0.02, 0.036, 0), (0.05, 0.020, 0), (0.11, 0.0, 0)]
    a = np.arange(6) / 6 * TAU
    mb.add_grid(np.array([np.stack([knot[0] + r * np.cos(a), knot[1] + r * np.sin(a), np.full(6, knot[2] - x)], -1)
                          for x, r, _ in prof]))
    # Loops from the first row up into the ice.
    for q in p[idx[0][0]:idx[0][0] + idx[0][1]]:
        th = math.atan2(q[1], q[0])
        sweep(mb, np.array([q, [0.99 * math.cos(th), 0.99 * math.sin(th), -0.03]]), cr * 1.1, 3, cap=False)
    ob = mb.build("Net")
    return paint(ob, "rope", lambda co, n: 1.0 + co.z / 1.7)


def ring_radius(t, f):
    """Soft swelling ice, closed smoothly around the hoop."""
    off = abs((t + math.pi) % TAU - math.pi)
    r = 0.074 + 0.010 * math.sin(3 * t + 0.8) + 0.007 * math.sin(7 * t + 2) + 0.010 * max(0, -math.sin(f))
    return 0.045 + (r - 0.045) * float(smoothstep(0.13, 0.30, off))


def build_ice():
    mb = MeshBuilder()
    n, m = 52, 9
    pts = np.zeros((n, m, 3))
    for i in range(n):
        t = i / n * TAU
        for j in range(m):
            f = j / m * TAU
            r = ring_radius(t, f)
            pts[i, j] = (1 + r * math.cos(f)) * math.cos(t), (1 + r * math.cos(f)) * math.sin(t), r * math.sin(f)
    mb.add_grid(pts, close_v=True)
    for t, ln, w in ((0.40, 0.36, .036), (0.53, 0.20, .028), (-0.42, 0.40, .040), (-0.56, 0.24, .030), (-0.70, 0.13, .024),
                     (1.35, 0.20, .030), (1.50, 0.12, .024), (2.30, 0.30, .036), (2.44, 0.16, .026), (3.25, 0.27, .034),
                     (3.40, 0.15, .026), (4.10, 0.34, .038), (4.24, 0.19, .028), (3.97, 0.14, .024), (4.95, 0.26, .034), (5.08, 0.14, .024)):
        s = np.array([0, 0.10, 0.45, 0.8, 1.0])
        r = np.array([1.25, 1.0, 0.70, 0.34, 0.03]) * w
        a = np.arange(6) / 6 * TAU
        c = np.array([1.005 * math.cos(t), 1.005 * math.sin(t), -0.035])
        mb.add_grid(np.array([np.stack([c[0] + rr * np.cos(a), c[1] + rr * np.sin(a), np.full(6, c[2] - q * ln)], -1)
                              for q, rr in zip(s, r)]))
    ob = mb.build("Ice")
    return paint(ob, "ice", lambda co, n: 0.42 + 0.50 * n.z if co.z > -0.10 else 0.55 + min(0.42, -co.z * 0.9))


def build_snow():
    """Snow resting on the hoop and the socket, plus the snowflakes."""
    out = []
    mb = MeshBuilder()
    for t0, t1, h in ((0.55, 1.75, 0.030), (2.15, 2.95, 0.024), (3.30, 4.55, 0.032), (4.85, 5.75, 0.028)):
        n, m = max(7, int((t1 - t0) * 9)), 6
        rows = []
        for i in range(n):
            k = i / (n - 1)
            t = t0 + (t1 - t0) * k
            end = math.sin(math.pi * k) ** 0.45 if 0 < k < 1 else 0.0
            half = (0.30 + 0.70 * end) * (1.05 + 0.20 * math.sin(9 * t)) * end + 0.05     # how far it wraps around
            row = []
            for j in range(m):
                q = j / (m - 1) * 2 - 1
                f = math.pi / 2 + q * half
                r = ring_radius(t, f) + (h * end * (1 - abs(q) ** 3.0) + 0.004 - 0.010 * (abs(q) > 0.99))
                row.append([(1 + r * math.cos(f)) * math.cos(t), (1 + r * math.cos(f)) * math.sin(t), r * math.sin(f)])
            rows.append(row[::-1])
        mb.add_grid(np.array(rows), close_u=False)
    drift = mb.build("Snow")
    out.append(paint(drift, "snow", lambda co, n: 0.25 + 0.75 * max(0, n.z)))
    return out


def flake(size, branches=2):
    """Chunky six pointed crystal: one arm shape, rotated."""
    mb = MeshBuilder()
    up = np.array([0, 0, 1.0])

    def blade(p0, p1, w0, w1, h):
        d = (p1 - p0) / np.linalg.norm(p1 - p0)
        side = np.cross(up, d)
        rows = [[c + side * w, c + up * hh, c - side * w, c - up * hh] for c, w, hh in ((p0, w0, h), (p1, w1, h * 0.8))]
        mb.add_grid(np.array(rows))
        tip, b = p1 + d * w1 * 1.1, rows[1]
        mb.add_raw([*b, tip], [[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]])

    for i in range(6):
        a = i * TAU / 6
        d = np.array([math.cos(a), math.sin(a), 0])
        blade(d * 0.05, d * 0.90, 0.085, 0.065, 0.055)
        for s, ln in ((0.40, 0.24), (0.66, 0.20)) if branches == 2 else ((0.52, 0.30),):
            for sg in (-1, 1):
                q = np.array([math.cos(a + sg * 1.0), math.sin(a + sg * 1.0), 0])
                blade(d * s, d * s + q * ln, 0.058, 0.046, 0.045)
    a = np.arange(6) / 6 * TAU + TAU / 12
    hexa = np.stack([np.cos(a), np.sin(a), 0 * a], -1)
    mb.add_grid(np.array([hexa * 0.0005 - up * 0.085, hexa * 0.20, hexa * 0.0005 + up * 0.085]))
    ob = mb.build("Snowflake")
    ob.data.transform(Matrix.Scale(size, 4))
    ob.data.update()
    return paint(ob, "snow", lambda co, n: 0.30 + 0.70 * min(1.0, abs(n.z)) + 0.2 * (co.length / size - 0.5))


def build_handle(root_matrix):
    out = []

    def part(name, col, pts, sides=12, hi=1.0):
        mb = MeshBuilder()
        lathe(mb, pts, sides, 1)
        ob = mb.build(name, sharp=42)
        ob.data.transform(root_matrix)
        ob.data.update()
        out.append(paint(ob, col, lambda co, n: 0.42 + 0.5 * n.z * hi))

    part("Socket", "blue", [(0.02, 0.0, 0), (0.02, 0.060, 0), (0.060, 0.092, 0.012), (0.120, 0.092, 0.012), (0.130, 0.074, 0),
                            (0.335, 0.074, 0)])
    part("Lock nut", "navy", [(0.330, 0.07, 0), (0.330, 0.100, 0.014), (0.500, 0.100, 0.020), (0.545, 0.050, 0)], 12)
    part("Shaft", "silver", [(0.50, 0.048, 0), (1.24, 0.048, 0)], 10, 1.1)
    part("Clip", "blue", [(0.82, 0.045, 0), (0.82, 0.062, 0.008), (0.90, 0.062, 0.008), (0.90, 0.045, 0)], 12)
    part("Grip", "grip", [(1.215, 0.045, 0), (1.215, 0.078, 0.012), (1.245, 0.090, 0.012), (1.295, 0.090, 0.012), (1.315, 0.076, 0.010),
                          (1.58, 0.087, 0.12), (1.835, 0.076, 0.010), (1.855, 0.088, 0.010), (1.895, 0.088, 0)])
    # Raised rings give the grip some shape without any texture.
    for x in np.linspace(1.375, 1.785, 6):
        rr = 0.080 + 0.0075 * math.sin((x - 1.315) / 0.52 * math.pi)
        part("Grip ring", "navy", [(x - 0.017, rr - 0.012, 0), (x - 0.009, rr + 0.006, 0), (x + 0.009, rr + 0.006, 0), (x + 0.017, rr - 0.012, 0)])
    part("Cap", "dark", [(1.893, 0.088, 0), (1.935, 0.084, 0.02), (1.975, 0.050, 0.02), (1.985, 0.0, 0)])
    # Tee around the hoop.
    prof = [(-0.20, 0.0), (-0.20, 0.076), (-0.185, 0.086), (-0.145, 0.086), (-0.135, 0.072), (-0.05, 0.072), (0.05, 0.072),
            (0.135, 0.072), (0.145, 0.086), (0.185, 0.086), (0.20, 0.076), (0.20, 0.0)]
    a = np.arange(12) / 12 * TAU
    mb = MeshBuilder()
    mb.add_grid(np.array([np.stack([(1 + r * np.cos(a)) * math.cos(t), (1 + r * np.cos(a)) * math.sin(t), r * np.sin(a)], -1)
                          for t, r in prof]))
    out.append(paint(mb.build("Tee", sharp=42), "blue", lambda co, n: 0.42 + 0.5 * n.z))
    return out


def join(obs, name, mat, parent):
    with bpy.context.temp_override(active_object=obs[0], selected_editable_objects=obs):
        if len(obs) > 1:
            bpy.ops.object.join()
    ob = obs[0]
    ob.name = ob.data.name = name
    ob.data.materials.clear()
    ob.data.materials.append(mat)
    ob.parent = parent
    return ob


def build(out):
    im = palette_image(out)
    root = bpy.data.objects.new("IceNetLowPoly", None)
    bpy.context.scene.collection.objects.link(root)
    hm = Matrix.Translation((1, 0, 0)) @ Matrix.Rotation(-HANDLE_TILT, 4, "Y")
    snow = build_snow()
    for t, size, tilt in ((4.02, 0.19, 0.40), (2.05, 0.18, 0.5), (5.20, 0.21, 0.42), (3.05, 0.15, 0.35)):
        ob = flake(size, 2 if size > 0.185 else 1)
        nrm = Vector((math.cos(t) * math.cos(tilt), math.sin(t) * math.cos(tilt), math.sin(tilt) + 0.35)).normalized()
        up = (Vector((0, 0, 1)) - nrm * nrm.z).normalized()
        rot = Matrix((up, nrm.cross(up), nrm)).transposed().to_4x4()
        ob.data.transform(Matrix.Translation(Vector((math.cos(t), math.sin(t), 0.05)) + up * size * 0.85) @ rot)
        snow.append(ob)
    for loc, size, rot in (((0.22, -0.02, 0.20), 0.19, (0.75, 0.10, 0.25)), ((0.42, 0.03, 0.19), 0.14, (0.65, -0.25, 0.85))):
        ob = flake(size, 2 if size > 0.185 else 1)
        ob.data.transform(hm @ Matrix.Translation(loc) @ base.Euler(rot).to_matrix().to_4x4())
        snow.append(ob)
    return [join([build_net()], "Net", material("LP_Net", im, 0.75), root),
            join([build_ice()], "Ice", material("LP_Ice", im, 0.18), root),
            join(snow, "Snow", material("LP_Snow", im, 0.55), root),
            join(build_handle(hm), "Handle", material("LP_Handle", im, 0.32), root)]


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--render", nargs="*", default=[], choices=list(base.CAMERAS))
    ap.add_argument("--samples", type=int, default=48)
    ap.add_argument("--scale", type=int, default=100)
    args = ap.parse_args(argv)
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    base.setup_render(args.samples)
    total = 0
    for o in build(out):
        o.data.calc_loop_triangles()
        total += len(o.data.loop_triangles)
        print(f"  {o.name}: {len(o.data.loop_triangles)} triangles")
    print("  total:", total)
    bpy.ops.export_scene.gltf(filepath=os.path.join(out, "ice_net_lowpoly.glb"), export_format="GLB")
    base.build_studio()
    base.build_cameras()
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = base.CAMERAS["hero"][5]
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "ice_net_lowpoly.blend"), compress=True)
    for name in args.render:
        sc.camera = bpy.data.objects[f"Camera {name}"]
        sc.render.resolution_x, sc.render.resolution_y = base.CAMERAS[name][5]
        sc.render.resolution_percentage = args.scale
        sc.render.filepath = os.path.join(out, f"lowpoly_{name}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
