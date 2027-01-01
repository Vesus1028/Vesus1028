# Ocean pack

Corals, seaweed, sea decoration, a ready reef and three low poly fish, made by script.

- `modelos/corais`, `algas`, `enfeites`, `peixes`: one `.glb` each, 1 unit = 1 stud, every mesh under 20k triangles.
- Fish (450 to 650 triangles): `Corpo`, `Cauda`, `NadadeiraE`, `NadadeiraD`. The moving parts turn
  around their own origin. They look to -Y in Blender.

```bash
python build_ocean.py --out out
python render_ocean.py out/modelos pictures each     # or: scene
```

Uses `../trees/build_trees.py` and `../trees/paint.py`. Not tested in Roblox Studio.
