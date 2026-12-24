# Magic feather (Blender)

The item that pays for the net enchantments. Low poly, built by script:
760 triangles, one 512 px texture.

| Mesh | Triangles | In Roblox |
|---|---|---|
| `Feather` | 712 | Keep the imported texture |
| `Glow` | 48 | Gems and marks. Material `Neon`, colour (115, 235, 255) |

- `magic_feather.glb`: import in Roblox Studio with **Import 3D**. About 2.7 studs
  tall, quill down, same look at the front and at the back.
- `renders/feather_icon.png`: 512 px icon with a transparent background.
- `magic_feather.blend`: editable Blender scene.
- `build_feather.py`: generates everything. The colours of the vane are in `VANE`.
  Uses helpers from `../enchant_table`, `../canoe` and `../ice_net`.

```bash
pip install bpy
python build_feather.py --out out --render hero icon
```
