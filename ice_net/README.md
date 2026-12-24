# Ice Net (Blender)

Remake of the ice net, built by script, in two styles.

## Low poly (for the game)

9.8 k triangles, 4 meshes (`Net`, `Ice`, `Snow`, `Handle`) and one shared 64 px
palette. Change the colours in `PALETTE`.

| File | What it is |
|---|---|
| `ice_net_lowpoly.glb` | Import this one in Roblox Studio with **Import 3D**. |
| `ice_net_lowpoly.blend` | Editable Blender scene. |
| `build_ice_net_lowpoly.py` | Generates both (uses helpers from `build_ice_net.py`). |
| `renders/lowpoly_hero.png` | Preview. |

```bash
python build_ice_net_lowpoly.py --out out --render hero
```

## Realistic

| File | What it is |
|---|---|
| `ice_net.blend` | Full quality scene (about 2.3 M triangles), with materials, lights and 4 cameras. Press F12 to render. Not in git (41 MB): create it with `--save`. |
| `ice_net.glb` | Lighter textured version: 27 k triangles in 9 meshes, PBR textures included (512 px). |
| `build_ice_net.py` | Generates both. Shapes, colours and sizes are set here. |

```bash
pip install bpy
python build_ice_net.py --out out --save            # ice_net.blend
python build_ice_net.py --out out --game            # ice_net.glb + textures
python build_ice_net.py --out out --render hero --samples 80
```

Roblox Studio: import `ice_net.glb` with **Import 3D**. Every mesh is under 10 k
triangles. The ice is exported opaque; a `Transparency` of 0.2 to 0.3 on
`IceNet_ice` shows the metal hoop inside it.
