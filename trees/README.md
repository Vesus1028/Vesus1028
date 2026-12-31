# Big trees

Eight trees made by script: coconut palm, oak, pink ipe with a tuiuiu nest (Pantanal), kapok
(Amazon), acacia and baobab (savanna), giant tree fern and scale tree (prehistoric island).

- `modelos/`: 9k to 20k triangles each, every mesh under 20k. `leves/`: 4k to 7k, for far away.
- 1 unit = 1 stud, 30 to 83 studs tall. Trunk and leaves are separate meshes.
- Leaves are cut in the mesh, so no transparency is needed. `render_trees.py` hides back faces.

```bash
python build_trees.py --out out
python render_trees.py out/modelos pictures [--line] [--close] [names]
```

Not tested in Roblox Studio.
