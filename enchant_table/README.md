# Enchanting table (Blender)

Low poly enchanting table for the bird game, built by script: 4,074 triangles,
one 512 px texture.

| Mesh | Triangles | In Roblox |
|---|---|---|
| `Table` | 3,584 | Keep the imported texture |
| `Egg` | 120 | Crystal egg and shards. Separate, so it can float and spin |
| `Runes` | 226 | Material `Neon`, colour (89, 219, 255) |
| `Flames` | 144 | Material `Neon`, colour (255, 158, 41) |

- `enchant_table.glb`: import in Roblox Studio with **Import 3D**. Made in studs,
  about 10 x 8 x 9, with the table top 3 studs high.
- `enchant_table.blend`: editable Blender scene (at one third of that size).
- `build_enchant_table.py`: generates both. Colours are in `kit.TONES` and
  `kit.MISC`. Uses helpers from `../canoe` and `../ice_net`.

The net goes on the glowing circle at the front of the table top. The underside
of the stone base is open, since it rests on the ground.

```bash
pip install bpy
python build_enchant_table.py --out out --render front close
```
