# Big trees

Eighteen trees made by script, three for each island (picture: `renders/arvores_bird.png`).

| Island | Trees |
|---|---|
| Beach | coqueiro, amendoeira_praia, mangue_praia |
| Forest | carvalho, araucaria, salgueiro |
| Pantanal | ipe_pantanal, caranda_pantanal, manduvi_pantanal |
| Amazon | sumauma_amazonia, acaizeiro_amazonia, embauba_amazonia |
| Savanna | acacia_savana, baoba_savana, candelabro_savana |
| Prehistoric | samambaia_gigante, arvore_escama, cavalinha_gigante |

- `modelos/`: 4k to 24k triangles each, every mesh under 20k. `leves/`: 2k to 8k, for far away.
- 1 unit = 1 stud, 30 to 83 studs tall. Trunk and leaves are separate meshes.
- Leaves are cut in the mesh, so no transparency is needed. `render_trees.py` hides back faces.

```bash
python build_trees.py --out out
python render_trees.py out/modelos pictures [--line] [--close] [names]
```

Not tested in Roblox Studio.
