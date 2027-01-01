"""Pictures of the exported .glb files, hiding back faces as Roblox does.
    python render_ocean.py models_folder out_folder each | scene
"""
import glob
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

src, out, mode = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), sys.argv[3]
names = sys.argv[4:]
os.makedirs(out, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
import addon_utils
addon_utils.enable("cycles", default_set=True)
sc = bpy.context.scene
sc.render.engine, sc.cycles.samples, sc.cycles.use_denoising, sc.cycles.max_bounces = "CYCLES", 26 if mode == "scene" else 24, True, 4
sc.view_settings.view_transform, sc.view_settings.look = "AgX", "AgX - Medium High Contrast"
sc.view_settings.exposure = 0.5
WATER = (0.015, 0.20, 0.42)
w = sc.world = bpy.data.worlds.new("w")
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.10, 0.42, 0.66, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 0.9
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy, sun.data.angle, sun.data.color = 4.2, 0.02, (1, 0.96, 0.85)
sun.rotation_euler = Vector((0.40, 0.65, -1.1)).to_track_quat("-Z", "Y").to_euler()
sc.collection.objects.link(sun)


def wrap(m, far):
    """Hides back faces and adds the blue of the water with the distance."""
    t = m.node_tree
    o = next(n for n in t.nodes if n.type == "OUTPUT_MATERIAL")
    last = o.inputs[0].links[0].from_socket
    for kind in ("back", "fog"):
        mx = t.nodes.new("ShaderNodeMixShader")
        if kind == "back":
            f, s = t.nodes.new("ShaderNodeNewGeometry").outputs["Backfacing"], t.nodes.new("ShaderNodeBsdfTransparent")
        else:
            c, r, s = t.nodes.new("ShaderNodeCameraData"), t.nodes.new("ShaderNodeMapRange"), t.nodes.new("ShaderNodeEmission")
            t.links.new(c.outputs["View Distance"], r.inputs[0])
            r.inputs[1].default_value, r.inputs[2].default_value = far * 0.22, far
            s.inputs[0].default_value = (*WATER, 1)
            f = r.outputs[0]
        t.links.new(f, mx.inputs[0])
        t.links.new(last, mx.inputs[1])
        t.links.new(s.outputs[0], mx.inputs[2])
        last = mx.outputs[0]
    t.links.new(last, o.inputs[0])


def noise_mat(name, c0, c1, scale):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    n, r, g, b = (t.nodes.new(k) for k in ("ShaderNodeTexNoise", "ShaderNodeValToRGB", "ShaderNodeTexCoord", "ShaderNodeBump"))
    n.inputs["Scale"].default_value, n.inputs["Detail"].default_value = scale, 8
    t.links.new(g.outputs["Object"], n.inputs["Vector"])
    t.links.new(n.outputs[0], r.inputs[0])
    r.color_ramp.elements[0].position, r.color_ramp.elements[1].position = 0.35, 0.65
    r.color_ramp.elements[0].color, r.color_ramp.elements[1].color = (*c0, 1), (*c1, 1)
    p = t.nodes["Principled BSDF"]
    p.inputs["Roughness"].default_value = 0.95
    t.links.new(n.outputs[0], b.inputs["Height"])
    b.inputs["Distance"].default_value = 0.3
    t.links.new(b.outputs[0], p.inputs["Normal"])
    t.links.new(r.outputs[0], p.inputs["Base Color"])
    return m


def load(f):
    was = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=f)
    e = bpy.data.objects.new(os.path.basename(f)[:-4], None)
    sc.collection.objects.link(e)
    for o in [o for o in bpy.data.objects if o not in was and o != e and o.parent is None]:
        o.parent = e
    return e


far = 75 if mode == "scene" else 400
x, y = np.meshgrid(np.linspace(-90, 90, 120), np.linspace(-40, 160, 120))
z = 0.30 * np.sin(x * 0.35 + 0.5 * np.sin(y * 0.2)) * np.sin(y * 0.28) + (0.5 * np.sin(x * 0.09) + 0.5 * np.cos(y * 0.11)) * (mode == "scene")
me = bpy.data.meshes.new("sand")
me.from_pydata(np.c_[x.ravel(), y.ravel(), z.ravel()].tolist(), [], [[i * 120 + j, i * 120 + j + 1, i * 120 + j + 121, i * 120 + j + 120] for i in range(119) for j in range(119)])
me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
me.materials.append(noise_mat("sand", (0.42, 0.33, 0.20), (0.66, 0.54, 0.35), 1.6))
sand = bpy.data.objects.new("sand", me)
sc.collection.objects.link(sand)
gz = lambda a, b: float(z[np.abs(y[:, 0] - b).argmin(), np.abs(x[0] - a).argmin()])

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera = cam


def shot(p, t, lens, name, size):
    cam.location, cam.data.lens = p, lens
    cam.rotation_euler = (Vector(t) - Vector(p)).to_track_quat("-Z", "Y").to_euler()
    sc.render.resolution_x, sc.render.resolution_y = size
    sc.render.filepath = os.path.join(out, name + ".png")
    bpy.ops.render.render(write_still=True)


def wrap_all():
    for m in bpy.data.materials:
        if m.use_nodes and m.node_tree:
            wrap(m, far)


if mode == "each":
    es = [load(f) for f in sorted(glob.glob(src + "/*/*.glb")) if not names or os.path.basename(f)[:-4] in names]
    wrap_all()
    bpy.context.view_layer.update()
    for e in es:
        for k in es:
            for o in k.children_recursive:
                o.hide_render = k != e
        fish = any("Cauda" in o.name for o in e.children_recursive)
        e.location.z = 1.9 if fish else 0
        bpy.context.view_layer.update()
        p = np.array([o.matrix_world @ Vector(c) for o in e.children_recursive if o.type == "MESH" for c in o.bound_box])
        mid, r = (p.min(0) + p.max(0)) / 2, np.linalg.norm(p.max(0) - p.min(0)) / 2
        d = Vector((0.85, -0.62, 0.22)) if fish else Vector((0.35, -1, 0.42))
        shot(Vector(mid) + d.normalized() * r * (3.0 if fish else 2.75), mid, 45, e.name, (640, 640))
else:
    F = {os.path.basename(f)[:-4]: f for f in glob.glob(src + "/*/*.glb")}
    made = {}
    rg = np.random.default_rng(6)

    def put(n, x, y, s=1.0, rot=None, z=None, tilt=0.0):
        if n not in made:
            made[n] = load(F[n])
            e = made[n]
        else:                                      # copies share the same mesh
            e = bpy.data.objects.new(n, None)
            sc.collection.objects.link(e)
            for o in made[n].children:
                c = o.copy()
                sc.collection.objects.link(c)
                c.parent = e
        e.location = (x, y, gz(x, y) - 0.1 if z is None else z)
        e.rotation_euler = (tilt, 0, rg.uniform(0, 6.28) if rot is None else rot)
        e.scale = [s] * 3
    for a in (("recife_pronto", 1, 6, 1.25, 0), ("coral_cerebro", -8.5, 0.5, 1.0, 0.3), ("coral_mesa", 11.5, 5.5, 1.1, 0), ("coral_galho", -10.5, 7.5, 1.15), ("coral_leque", -5.5, 12, 1.35, 0.1), ("esponja_tubo", 9.0, -0.8, 0.85, 0.4), ("anemona", -3.2, -2.2, 0.8),
              ("coral_alface", 4.6, -2.4, 0.85), ("alga_vermelha", 0.8, -3.2, 0.7), ("estrela_do_mar", -1.4, -6.0, 0.6, 0.4), ("concha_perola", 1.9, -6.6, 0.62, 0.35), ("alga_fita", -12.8, 2.0, 0.9), ("alga_fita", 14.5, 1.0, 0.95), ("alga_fita", -6.2, 4.2, 0.7), ("pedra_mar", 15.5, 9.5, 1.2),
              ("alga_gigante", -16, 14, 1.0), ("alga_gigante", 17, 17, 1.0), ("alga_gigante", -9, 24, 1.05), ("alga_gigante", 8, 27, 1.1), ("alga_gigante", 25, 27, 1.0), ("alga_gigante", -25, 25, 1.0), ("recife_pronto", -20, 32, 1.5), ("recife_pronto", 20, 36, 1.5, 2), ("coral_galho", 8.5, 14, 1.3), ("coral_mesa", -14, 20, 1.3)):
        put(*a)
    for a in (("peixe_palhaco", -2.6, -4.6, 0.75, 2.05, 3.3), ("peixe_palhaco", -4.9, -2.6, 0.62, 1.7, 3.9), ("peixe_cirurgiao", 5.0, -3.2, 0.85, -1.9, 5.4), ("peixe_cirurgiao", 8.4, 1.5, 0.8, -1.75, 7.6), ("peixe_cirurgiao", 2.4, 1.0, 0.75, -1.65, 8.9), ("baiacu", -6.0, -3.0, 0.72, 0.75, 7.0), ("baiacu", 12, 8, 0.9, -0.9, 9.5)):
        put(*a)
    for i in range(16):
        put("peixe_cirurgiao", rg.uniform(-14, 14), rg.uniform(16, 30), 0.8, 1.6 + rg.uniform(-0.2, 0.2), rg.uniform(9, 16))
    wrap_all()
    # Plate with holes over the scene: light that dances on the sand
    bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, 60))
    m = bpy.data.materials.new("light")
    m.use_nodes = True
    t = m.node_tree
    v, g, r, tr = (t.nodes.new(k) for k in ("ShaderNodeTexVoronoi", "ShaderNodeTexCoord", "ShaderNodeValToRGB", "ShaderNodeBsdfTransparent"))
    n, mx = t.nodes.new("ShaderNodeTexNoise"), t.nodes.new("ShaderNodeVectorMath")
    v.feature, v.inputs["Scale"].default_value, n.inputs["Scale"].default_value = "SMOOTH_F1", 0.34, 0.5
    mx.operation = "MULTIPLY_ADD"
    mx.inputs[1].default_value = (2.5, 2.5, 0)
    t.links.new(g.outputs["Object"], n.inputs["Vector"])
    t.links.new(n.outputs["Color"], mx.inputs[0])
    t.links.new(g.outputs["Object"], mx.inputs[2])
    t.links.new(mx.outputs[0], v.inputs["Vector"])
    t.links.new(v.outputs["Distance"], r.inputs[0])
    r.color_ramp.elements[0].position, r.color_ramp.elements[1].position = 0.28, 0.62
    r.color_ramp.elements[0].color, r.color_ramp.elements[1].color = (0.45, 0.45, 0.45, 1), (1, 1, 1, 1)
    t.links.new(r.outputs[0], tr.inputs[0])
    t.links.new(tr.outputs[0], next(x for x in t.nodes if x.type == "OUTPUT_MATERIAL").inputs[0])
    bpy.context.object.data.materials.append(m)
    bpy.context.object.visible_camera = False
    w.node_tree.nodes["Background"].inputs[0].default_value = (*WATER, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 1.0
    a = bpy.data.objects.new("fill", bpy.data.lights.new("fill", "SUN"))
    a.data.energy, a.data.color, a.data.use_shadow = 1.0, (0.35, 0.75, 1.0), False
    a.rotation_euler = Vector((-0.5, 1, -0.3)).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(a)
    sun.data.energy = 6.5
    shot((0.5, -22, 7.0), (0.5, 4, 3.9), 30, "scene", (1920, 1080))
