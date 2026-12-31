"""Pictures made from the exported .glb files, hiding back faces as Roblox does.
    python render_trees.py models_folder out_folder [--line] [--close] [names]
"""
import glob
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

src, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
opt = [a for a in sys.argv[3:] if a.startswith("--")]
names = [a for a in sys.argv[3:] if not a.startswith("--")]
os.makedirs(out, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
import addon_utils
addon_utils.enable("cycles", default_set=True)
sc = bpy.context.scene
sc.render.engine, sc.cycles.samples, sc.cycles.use_denoising, sc.cycles.max_bounces = "CYCLES", 24, True, 4
sc.view_settings.view_transform, sc.view_settings.look = "AgX", "AgX - Medium High Contrast"
sc.view_settings.exposure = 0.35
w = sc.world = bpy.data.worlds.new("w")
w.use_nodes = True
t = w.node_tree
co, sp, rp = t.nodes.new("ShaderNodeTexCoord"), t.nodes.new("ShaderNodeSeparateXYZ"), t.nodes.new("ShaderNodeValToRGB")
t.links.new(co.outputs["Generated"], sp.inputs[0])
t.links.new(sp.outputs[2], rp.inputs[0])
rp.color_ramp.elements[0].color, rp.color_ramp.elements[1].color, rp.color_ramp.elements[1].position = (0.42, 0.72, 0.95, 1), (0.05, 0.22, 0.68, 1), 0.6
t.links.new(rp.outputs[0], t.nodes["Background"].inputs[0])
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy, sun.data.angle, sun.data.color = 4.2, 0.03, (1, 0.93, 0.80)
sun.rotation_euler = Vector((0.55, 0.75, -0.95)).to_track_quat("-Z", "Y").to_euler()
sc.collection.objects.link(sun)


def mat(name, c0, c1, scale):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    n, r = t.nodes.new("ShaderNodeTexNoise"), t.nodes.new("ShaderNodeValToRGB")
    n.inputs["Scale"].default_value, n.inputs["Detail"].default_value = scale, 8
    g = t.nodes.new("ShaderNodeTexCoord")
    t.links.new(g.outputs["Object"], n.inputs["Vector"])
    t.links.new(n.outputs[0], r.inputs[0])
    r.color_ramp.elements[0].position, r.color_ramp.elements[1].position = 0.35, 0.65
    r.color_ramp.elements[0].color, r.color_ramp.elements[1].color = (*c0, 1), (*c1, 1)
    p = t.nodes["Principled BSDF"]
    p.inputs["Roughness"].default_value = 0.95
    t.links.new(r.outputs[0], p.inputs["Base Color"])
    return m


bpy.ops.mesh.primitive_plane_add(size=1600)
bpy.context.object.data.materials.append(mat("grass", (0.045, 0.17, 0.018), (0.11, 0.30, 0.035), 0.5))


def cube(c, s, col):
    bpy.ops.mesh.primitive_cube_add(size=1, location=c, scale=s)
    o = bpy.context.object
    b = o.modifiers.new("b", "BEVEL")
    b.width = 0.08
    o.data.materials.append(mat("p", col, col, 1))
    return o


def player(x, y):                                  # 5 studs, to show the size
    for q in (cube((x, y, 3), (2, 1, 2), (0.02, 0.12, 0.6)), cube((x - 0.5, y, 1), (0.96, 1, 2), (0.03, 0.05, 0.12)), cube((x + 0.5, y, 1), (0.96, 1, 2), (0.03, 0.05, 0.12)),
              cube((x - 1.5, y, 3), (0.96, 1, 2), (0.9, 0.5, 0.06)), cube((x + 1.5, y, 3), (0.96, 1, 2), (0.9, 0.5, 0.06)), cube((x, y, 4.6), (1.2, 1.2, 1.2), (0.9, 0.5, 0.06))):
        guys.append(q)


guys, trees = [], {}
files = sorted(glob.glob(src + "/*.glb"))
order = ["coqueiro", "amendoeira", "mangue", "carvalho", "araucaria", "salgueiro", "ipe", "caranda", "manduvi", "sumauma", "acai", "embauba", "acacia", "baoba", "candelabro", "samambaia", "arvore", "cavalinha"]
files.sort(key=lambda f: next(i for i, k in enumerate(order) if os.path.basename(f).startswith(k)))
for f in files:
    n = os.path.basename(f)[:-4]
    if names and n not in names:
        continue
    was = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=f)
    trees[n] = [o for o in bpy.data.objects if o not in was]
for m in {s.material for o in sum(trees.values(), []) for s in o.material_slots}:
    t = m.node_tree                                # back faces do not show in Roblox
    o = next(n for n in t.nodes if n.type == "OUTPUT_MATERIAL")
    was = o.inputs[0].links[0].from_socket
    mx, g, tr = (t.nodes.new(k) for k in ("ShaderNodeMixShader", "ShaderNodeNewGeometry", "ShaderNodeBsdfTransparent"))
    t.links.new(g.outputs["Backfacing"], mx.inputs[0])
    t.links.new(was, mx.inputs[1])
    t.links.new(tr.outputs[0], mx.inputs[2])
    t.links.new(mx.outputs[0], o.inputs[0])
bpy.context.view_layer.update()


def box(obs):
    p = np.array([o.matrix_world @ Vector(c) for o in obs if o.type == "MESH" for c in o.bound_box])
    return p.min(0), p.max(0)


cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.clip_end = 3000
sc.collection.objects.link(cam)
sc.camera = cam


def shot(p, t, lens, name, size):
    cam.location, cam.data.lens = p, lens
    cam.rotation_euler = (Vector(t) - Vector(p)).to_track_quat("-Z", "Y").to_euler()
    sc.render.resolution_x, sc.render.resolution_y = size
    sc.render.filepath = os.path.join(out, name + ".png")
    bpy.ops.render.render(write_still=True)


if "--line" in opt:
    x = 0
    for n, obs in trees.items():
        lo, hi = box(obs)
        x += -lo[0]
        for o in obs:
            if o.parent is None:
                o.location.x += x
        player(x + 6, -16)
        x += hi[0] + 3
    H = max(box(o)[1][2] for o in trees.values())
    shot((x / 2, -x * 1.02, 24), (x / 2, 0, H * 0.43), 36, "line", (1920, 760))
else:
    player(0, 0)
    for n, obs in trees.items():
        for k, v in trees.items():
            for o in v:
                o.hide_render = k != n
        lo, hi = box(obs)
        h = hi[2]
        for i, q in enumerate(guys):
            q.location.x += lo[0] * 0.55 - (0 if i else 0) - getattr(player, "x", 0)
            q.location.y = -max(9, h * 0.18)
        player.x = lo[0] * 0.55
        r = max(h, (hi[0] - lo[0]) * 1.0)
        shot((r * 0.55, -r * 1.36, h * 0.30), ((lo[0] + hi[0]) / 2, 0, h * 0.47), 38, n, (640, 720))
        if "--close" in opt:
            shot((r * 0.14, -r * 0.42, 6), (0, 0, h * 0.62), 24, n + "_c", (640, 720))
