"""Lighter hatchery with baked textures for Roblox Studio (Import 3D).
    python export_game.py --out out        -> hatchery_game.glb
"""
import argparse
import os

import bpy
import bmesh                                   # only exists after bpy
import numpy as np

import build_hatchery as h

STUDS = 2.4                                    # studs per scene unit
# object: (share of the triangles kept, texture size)
PLAN = {"Stones": (0.30, 1024), "Trunk": (0.42, 1024), "Collar": (0.6, 512), "Nest": (0.60, 1024), "Gold": (0.32, 512), "Gems": (0.7, 256), "Crystals": (1, 512),
        "NestCrystals": (1, 256), "NestFeathers": (0.75, 512), "WingL": (1, 1024), "WingR": (1, 1024), "HeatStoneL": (1, 64), "HeatStoneR": (1, 64), "Runes": (0.4, 0)}
DOUBLE = ("NestFeathers", "WingL", "WingR")


def select(*obs):
    bpy.ops.object.select_all(action="DESELECT")
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]


def clean(o, keep):
    select(o)
    if o.name not in DOUBLE:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-4)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(o.data)
        bm.free()
    if keep < 1:
        m = o.modifiers.new("dec", "DECIMATE")
        m.ratio = keep
        bpy.ops.object.modifier_apply(modifier="dec")


def unwrap(o):
    select(o)
    uv = o.data.uv_layers.new(name="Bake")
    o.data.uv_layers.active = uv
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.004)
    bpy.ops.object.mode_set(mode="OBJECT")


def bake(obs, name, size, metal, rough, folder, margin=4):
    """Colour and normal maps of objects that share a material, then a plain material with them."""
    mat = obs[0].data.materials[0]
    t = mat.node_tree
    p = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")
    out = next(n for n in t.nodes if n.type == "OUTPUT_MATERIAL")
    old = out.inputs[0].links[0].from_socket
    em = t.nodes.new("ShaderNodeEmission")
    t.links.new(p.inputs["Base Color"].links[0].from_socket, em.inputs[0])
    ims = []
    for kind in ("color", "normal"):
        im = bpy.data.images.new(f"{name}_{kind}", size, size)
        if kind == "normal":
            im.colorspace_settings.name = "Non-Color"
        tx = t.nodes.new("ShaderNodeTexImage")
        tx.image = im
        t.nodes.active = tx
        t.links.new(em.outputs[0] if kind == "color" else old, out.inputs[0])
        select(*obs)
        bpy.ops.object.bake(type="EMIT" if kind == "color" else "NORMAL", margin=margin)
        im.filepath_raw, im.file_format = os.path.join(folder, f"{name}_{kind}.png"), "PNG"
        im.save()
        im.pack()
        ims.append(im)
        t.nodes.remove(tx)
    t.links.new(old, out.inputs[0])
    t.nodes.remove(em)
    n = h.base.Nodes(f"{name}Mat")
    uv = n.new("UVMap", {"uv_map": "Bake"}).outputs[0]
    nm = n.new("NormalMap", {"uv_map": "Bake"}, Color=n.new("TexImage", {"image": ims[1]}, Vector=uv).outputs[0])
    q = n.new("BsdfPrincipled", Base_Color=n.new("TexImage", {"image": ims[0]}, Vector=uv).outputs[0], Roughness=rough, Metallic=metal, Normal=nm.outputs[0])
    return n.finish(q.outputs[0])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    out = os.path.abspath(ap.parse_args().out)
    tex = os.path.join(out, "textures")
    os.makedirs(tex, exist_ok=True)
    sc, mats, root, egg, shards, core = h.build_scene(4)
    sc.cycles.use_denoising = False
    done = []
    for name, (keep, size) in PLAN.items():
        o = bpy.data.objects[name]
        clean(o, keep)
        if size:
            unwrap(o)
            done.append((o, bake([o], name, size, 1.0 if name == "Gold" else 0.0, {"Gold": 0.32, "Crystals": 0.15, "NestCrystals": 0.15, "Gems": 0.12, "WingL": 0.5, "WingR": 0.5}.get(name, 0.8), tex)))
    # All the pieces of the egg share one texture, one square for each
    obs = [s[0] for s in shards]
    for k, o in enumerate(obs):
        clean(o, 0.55)
        unwrap(o)
        lay = o.data.uv_layers["Bake"].data
        uv = np.zeros(len(lay) * 2, np.float32)
        lay.foreach_get("uv", uv)
        uv = (uv.reshape(-1, 2) * 0.94 + 0.03 + np.array([k % 8, k // 8])) / 8
        lay.foreach_set("uv", uv.astype(np.float32).ravel())
    shell = bake(obs, "Egg", 1024, 0.0, 0.22, tex, 2)
    done += [(o, shell) for o in obs]
    for o, m in done:
        o.data.materials[0] = m
    for o in list(root.children) + obs:
        for nm in [u.name for u in o.data.uv_layers if u.name != "Bake" and len(o.data.uv_layers) > 1]:
            o.data.uv_layers.remove(o.data.uv_layers[nm])
        for c in list(o.data.color_attributes):
            o.data.color_attributes.remove(c)
        if o.name in DOUBLE:                    # Roblox hides back faces: give feathers a back
            bm = bmesh.new()
            bm.from_mesh(o.data)
            g = bmesh.ops.duplicate(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:])["geom"]
            bmesh.ops.reverse_faces(bm, faces=[f for f in g if isinstance(f, bmesh.types.BMFace)])
            bm.to_mesh(o.data)
            bm.free()
    n = h.base.Nodes("RunesPlain")
    bpy.data.objects["Runes"].data.materials[0] = n.finish(n.new("BsdfPrincipled", Base_Color=(0.10, 0.65, 1.0, 1), Roughness=0.4).outputs[0])
    bpy.data.objects.remove(core)
    egg.parent = root
    root.scale = [STUDS] * 3
    tot = 0
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.data.calc_loop_triangles()
            tot += len(o.data.loop_triangles)
            if not o.name.startswith("Shard"):
                print(f"TRI {o.name}: {len(o.data.loop_triangles)}")
    print("TRI total", tot)
    bpy.ops.export_scene.gltf(filepath=os.path.join(out, "hatchery_game.glb"), export_format="GLB", export_image_format="JPEG", export_jpeg_quality=88, export_apply=True, export_animations=False)


if __name__ == "__main__":
    main()
