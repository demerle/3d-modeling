# KX90 3-fan graphics card: hero hard-surface asset

A fictional brand ("KESTREL KX90"), built in Blender code from real 3-fan GPU proportions (322 × 135 × 62 mm).

| File | What it is |
|---|---|
| `game4k/kx90_gpu.glb` | **The game asset.** 27,650 triangles, 1 material, 4K albedo, normal, ORM and emission. Imports into Godot 4 with 0 errors. |
| `gpu.blend` | High-poly source: 168,652 triangles, procedural materials (Cycles). |
| `final/`, `final_night/` | Cycles renders of the high-poly. |
| `final_game/`, `final_game_night/` | EEVEE real-time renders of the exported GLB, used as a game-engine proxy. |

```bash
B=~/projects/3d-modeling/tools/blender
$B -b --factory-startup -P build_gpu.py -- $PWD/gpu.blend                     # high-poly, ~7 s
$B -b --factory-startup -P build_gpu.py -- $PWD/gpu_low.blend --game          # low-poly from the same code
$B -b --factory-startup -P export_game.py -- $PWD/gpu.blend $PWD/gpu_low.blend $PWD/game4k --res 4096   # bake + GLB, ~2 min
$B -b -P render.py -- gpu.blend out --views hero,top,back,io,fan --samples 384 --res 1920 [--mood night]
$B -b -P render.py -- game4k/kx90_gpu.glb out --engine eevee                   # real-time check of the game file
```

**Change the design:** edit dimensions and parts in `build_gpu.py`, and colours and finishes in `materials.py` (for example, `armor` is the machined frame). Then rerun the three commands.

**Godot:** copy the GLB in. The pivot is at the backplate's corner plane and the units are metres. Set the emission energy to taste: 2–3 indoors, 5+ for neon scenes.

**Known limits:**
- Fan blade silhouettes are slightly faceted at macro distance.
- Heat pipes pass through the fins without collars.
- The PCB is detailed only where it shows at the edges.
