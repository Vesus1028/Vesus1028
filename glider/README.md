# Bird glider

Glider with bird wings for the player: painted feather cloth, bent wood, gold rings, a bird
head, crystals, ribbons and a handle. The wind moves the cloth, the feathers and the ribbons.

- `glider_game.glb`: 40,522 triangles in 6 meshes (each under 20k), 16 studs wide, baked textures.
  `WingLMesh` and `WingRMesh` are separate, `GemsMesh` can be Neon. Front looks to -Y in Blender.
- `glider.blend`: animated scene. `renders/glider.mp4`: 11 s video with sound.

```bash
python build_glider.py --out out                   # glider.blend
python build_glider.py --out out --frames 1 264    # frames
python finish_video.py out                         # glider.mp4
python build_glider.py --out game --game           # glider_game.glb
```

Not tested in Roblox Studio. The importer does not bring the wind: move the wings by script.
