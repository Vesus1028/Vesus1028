# Ice Net (Blender)

Realistic remake of the low poly ice net, built by script.

| File | What it is |
|---|---|
| `ice_net.blend` | Full quality scene (about 2.3 M triangles), with materials, lights and 4 cameras. Press F12 to render. Not in git (41 MB): create it with `--save`. |
| `ice_net.glb` | Light version for the game: 27 k triangles in 9 meshes, PBR textures included (512 px). |
| `build_ice_net.py` | Generates both. Shapes, colours and sizes are set here. |
| `renders/` | Final images. |

```bash
pip install bpy
python build_ice_net.py --out out --save            # ice_net.blend
python build_ice_net.py --out out --game            # ice_net.glb + textures
python build_ice_net.py --out out --render hero --samples 80
```

Roblox Studio: import `ice_net.glb` with **Import 3D**. Every mesh is under 10 k
triangles. The ice is exported opaque; a `Transparency` of 0.2 to 0.3 on
`IceNet_ice` shows the metal hoop inside it.
