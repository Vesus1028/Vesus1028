# Canoe (Blender)

Low poly wooden canoe, built by script: 2,976 triangles, one 512 px texture.

| Mesh | Triangles | Notes |
|---|---|---|
| `Canoe` | 2,026 | Hull, three benches, floor and fore deck |
| `Paddle` | 200 | Optional, can be deleted |
| `Rope` | 750 | Optional, can be deleted |

- `canoe_lowpoly.glb`: import in Roblox Studio with **Import 3D**.
- `canoe_lowpoly.blend`: editable Blender scene.
- `build_canoe.py`: generates both. Wood colours are in `TONES`, the hull shape
  in `beam`, `sheer` and `keel`. Uses helpers from `../ice_net`.

The bow points to +X and up is +Z in Blender.

```bash
pip install bpy
python build_canoe.py --out out --render side top
```
