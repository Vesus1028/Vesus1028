# Magic hatchery (Blender)

Hatchery ("chocadeira") for the bird game and the hatching of the secret bird, all
built by script. Matches the enchanting table and the magic feather.

- `hatchery_game.glb`: for Roblox Studio (**Import 3D**). About 59,000 triangles, every
  mesh under 20,000, baked colour and normal textures, about 10 studs tall.
- `hatchery.blend`: full scene with the animation (press play in Blender).
- `finish_video.py`: turns the rendered frames into the finished animation, 14 s, with sound.

| Mesh in the GLB | In Roblox |
|---|---|
| `Shard00` to `Shard59` | The egg, already broken in 60 pieces that fit together |
| `Runes` | Material `Neon`, colour (45, 185, 255) |
| `HeatStoneL`, `HeatStoneR` | Material `Neon`, colour (255, 130, 40) |
| everything else | Keep the imported texture |

Timeline of the animation in seconds: 2.0 first tremble, 3.3 first cracks,
4.7 stronger tremble, 5.6 light grows, 7.0 burst, 8.4 wings open, 9.0 reveal.

```bash
pip install bpy pillow
python build_hatchery.py --out out --samples 6 --size 960 540 --frames 1 336
python finish_video.py out
python export_game.py --out out
```

## Eye that shows the rarity

`renders/hatching_eye.mp4`: the hatching with the eye scene (5.3 s to 9.0 s) and, from
17.7 s, the eye of each rarity. Colours and pupils are in `EYES` in `eye_peek.py`.

```bash
python eye_peek.py --out out --rarity secreto
python eye_peek.py --out out --rarity mitico --crop      # also raro, epico, lendario
python finish_eye_video.py out
```
