"""Check a .glb for Roblox: triangles per mesh, UVs, reversed faces, and pictures from 4 sides.
    python check_model.py model.glb out_folder
"""
import collections
import math
import os
import sys

import bpy
from mathutils import Vector

src, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
os.makedirs(out, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
sc = bpy.context.scene
bpy.context.view_layer.update()
obs = [o for o in sc.objects if o.type == "MESH"]
pts = [o.matrix_world @ Vector(c) for o in obs for c in o.bound_box]
lo, hi = (Vector([f(p[i] for p in pts) for i in range(3)]) for f in (min, max))
mid, R = (lo + hi) / 2, (hi - lo).length / 2
print("size (width, depth, height): %.2f x %.2f x %.2f" % tuple(hi - lo))

bad, hits = collections.Counter(), collections.Counter()
dg = bpy.context.evaluated_depsgraph_get()
for k in range(8):
    for el in (0.15, 0.7):
        a = k * math.tau / 8 + 0.2
        d = Vector((math.sin(a) * math.cos(el), -math.cos(a) * math.cos(el), math.sin(el)))
        r = d.cross(Vector((0, 0, 1))).normalized()
        u = r.cross(d)
        for i in range(-50, 51):
            for j in range(-50, 51):
                ok, _, n, _, ob, _ = sc.ray_cast(dg, mid + d * R * 3 + (r * i + u * j) * R / 50, -d)
                if ok:
                    hits[ob.name] += 1
                    bad[ob.name] += n.dot(d) < 0
total = 0
for o in obs:
    o.data.calc_loop_triangles()
    n = len(o.data.loop_triangles)
    total += n
    share = 100 * bad[o.name] / max(hits[o.name], 1)
    warn = (" OVER 20000 TRIANGLES" if n >= 20000 else "") + (" NO UV" if not o.data.uv_layers else "") + (" REVERSED FACES" if share > 3 else "")
    if warn or len(obs) < 25:
        print(f"{o.name}: {n} triangles, {share:.1f}% reversed{warn}")
print(f"meshes: {len(obs)}, total: {total} triangles")
print("Two sided parts (feathers with a copy for the back) always show as reversed.")

import addon_utils
addon_utils.enable("cycles", default_set=True)
sc.render.engine, sc.cycles.samples, sc.cycles.use_denoising = "CYCLES", 8, True
sc.world = bpy.data.worlds.new("w")
sc.world.use_nodes = True
sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.35, 0.5, 0.75, 1)
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 3
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
for o in (sun, cam):
    sc.collection.objects.link(o)
sc.camera, cam.data.type, cam.data.ortho_scale, cam.data.clip_end = cam, "ORTHO", R * 1.9, R * 20
sc.render.resolution_x = sc.render.resolution_y = 480
files = []
for k, a in enumerate((-25, 65, 155, 245)):
    a = math.radians(a)
    d = Vector((math.sin(a), -math.cos(a), 0.35)).normalized()
    cam.location = mid + d * R * 5
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    sun.rotation_euler = (-(d + Vector((0.3, 0.2, 0.7)))).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = os.path.join(out, f"view{k}.png")
    bpy.ops.render.render(write_still=True)
    files.append(sc.render.filepath)
from PIL import Image
sheet = Image.new("RGB", (960, 960))
for k, f in enumerate(files):
    sheet.paste(Image.open(f).convert("RGB"), (k % 2 * 480, k // 2 * 480))
sheet.save(os.path.join(out, "check.png"))
print("open", os.path.join(out, "check.png"))
