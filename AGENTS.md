# 3D modelling: the hero asset standard (KX90 GPU workflow)

**The bar for every 3D task:** the KESTREL KX90 graphics card in `reference/kx90-gpu`. Open its `final/hero.png` and `final_game/hero.png` before starting. A finished asset must look like a product photo in Cycles and hold up in a real-time engine at normal play distance. If it doesn't, it isn't done.

Root: `~/projects/3d-modeling`. Set `H=~/projects/3d-modeling/kit` and `B=~/projects/3d-modeling/tools/blender` (portable Blender 5.2, no install).
Rules: free, local tools only (no paid add-ons, accounts or cloud); output must be usable commercially in the US; Godot 4 is the target engine.

| `kit/` file | Job |
|---|---|
| `herokit.py` | Geometry helpers: `outline_prism`, `rrect`, `box`, `cyl`, `cut` (EXACT boolean), `join`, `finish` (bevel + weighted normals), `assign`, `text`, `instance`, `save`. `K.LOW` is true under `--game`. |
| `matlib.py` | `pbr()` layered procedural material, plus `preset(kind, **overrides)`: 21 finishes tuned on the GPU (machined_alu, diamond_chamfer, anodized_dark, raw_alu, brushed_steel, black_oxide, nickel, gold, matte_plastic, satin_plastic, nylon, soldermask, diffuser, ink_*, ...). |
| `render.py` | Cycles or EEVEE review renders of any .blend or .glb, auto-framed and lit to its size. Studio and night moods, close-ups, contact sheet. |
| `export_game.py` | Bakes high onto low (4K albedo, normal, ORM, emission) and writes one-material GLB. |
| `template_build.py` | A worked example (power bank) using every technique. **Copy it to start.** Its outputs (review renders, game GLB, EEVEE check) are in `examples/volta-powerbank/`. |

The GPU's own scripts in `reference/kx90-gpu` are the frozen reference (its README has its rebuild commands). Read `build_gpu.py` for advanced parts: fan blades, fin stacks, bent heat pipes, connectors.

## Which route
- **Manufactured, precise or symmetric** (electronics, weapons, vehicle parts, machines, tools, furniture with straight lines): this workflow.
- **Organic or one-off** (creatures, rocks, sculpted props): this workflow doesn't fit. Use the AI pipeline in `~/projects/ai-3d-eval` (its AGENTS.md), then judge the result with this page's checklist and `$B -b -P $H/render.py -- x.glb out --engine eevee --sheet`.

## Workflow
Work in `~/projects/3d-modeling/assets-wip/<asset>/` (or the game repo). Each step names its output; don't skip the review.

**0. Reference (15 min).**
- Collect 3–6 real photos of the object type into `ref/`, for your eyes only. Never ship them.
- Write down real overall dimensions and the 5–10 **signature features** that make it read as the real thing. For the GPU: fin comb visible through the shroud, swept fan blades with a mirrored middle fan, a backplate with a cut-out, a PCIe edge with gold fingers, a bracket with ports, a 16-pin connector, screws.
- Choose a fictional brand name. No real logos or trademarks.

**1. High-poly in code (`build_<asset>.py`, copy of the template).**
- Metres, Z up, front faces −Y, resting on z=0. Real dimensions as named constants at the top.
- Build each part as a function returning objects. Shape it with `outline_prism`/`rrect` plus EXACT `cut()`s, and put the details in real geometry: holes, grooves, steps, screws.
- **Every hard edge gets `finish()`:** 0.3–1.0 mm bevel, 2–3 segments, weighted normals. Razor edges are the #1 CG tell.
- On machined metal, set `edge_slot=1` with `diamond_chamfer` as the second material, so the bevel becomes a polished, bright chamfer.
- Repeated parts use `instance()`. Break exact clones: mirror one fan, rotate each by a different amount, vary the screw angle.
- Circles over ~3 cm across use `n=K.NC`. Curved tubes use exact arcs (POLY splines), never auto Bezier, which kinks.
- Text and logos come from `K.text()` (put them under `if not K.LOW`). Check they don't read mirrored: a rotation about Y mirrors text, so flip about X instead.
- End with `K.save("ROOT")`. It prints `HERO_SAVED ... tris=`.
- High budget: 100–200k triangles for a hero prop. The build takes seconds, so iterate freely.

**2. Materials (`matlib.preset` / `pbr`).**
- Start from presets and override one thing at a time: `preset("matte_plastic", base=(0.3, 0.02, 0.02))`.
- Every material has micro bump, roughness variation, and (where it makes sense) dust in crevices and faint smudges.
- Base-colour variation stays ≤ 2% (`base_var`). More reads as dirty and blotchy.
- Dark parts are never pure black. Plastics sit at 0.016–0.03 albedo; metals have metallic 1.0.
- Emissive parts are a dark diffuser plus hotspots (`led_pitch`), never a flat white strip. Glow 2.5 (studio) or 3 (night).
- Use structured procedural patterns (lines, grids); noise-cell patterns (Voronoi) read as cracked tile.

**3. Review renders.**
```bash
$B -b -P $H/render.py -- x.blend r1 --views hero,front,side,top,back,under --res 1280 --samples 128 --sheet
$B -b -P $H/render.py -- x.blend r1m --views "" --macro=X,Y,Z --macro=X2,Y2,Z2 --res 1280   # close-ups of signature details
```
- Look at `sheet.jpg` beside the reference photos. Write the defects down as a list, fix the worst ones, render again into `r2`, `r3` ...
- The GPU took **6 rounds**. Plan on 4–6. Stop when two rounds in a row find nothing a viewer would notice at a normal distance.
- `--macro=` needs the `=` (negative coordinates otherwise parse as flags).

**4. Low-poly from the same code.**
`$B -b --factory-startup -P build_x.py -- $PWD/x_low.blend --game`
- `finish()` keeps 1 segment on bevels ≥ 0.6 mm and drops smaller ones. Labels are skipped.
- Keep small high-contrast details as geometry when the bake smears them. On the GPU those were the PCIe pads.
- Game budget for a hero prop: 15–30k triangles (GPU: 27,650; template: 5,812).

**5. Bake and export.**
```bash
$B -b --factory-startup -P $H/export_game.py -- $PWD/x.blend $PWD/x_low.blend $PWD/game --name x --res 4096 --shrink raw_alu=0.18
```
- Takes about 30 s at 2K, or 2 min at 4K.
- `--cage` must stay under half the thinnest part. The default 0.7 mm suits parts ≥ 1.4 mm thick; set `--ray` to 2× the cage.
- `--shrink` gives big uniform surfaces less texture space (material names are listed in the build). Faces no ray can escape from get 8% automatically.
- Output: `game/x.glb` (one material, 4 maps as WEBP), plus PNG maps and `x_game.blend`.

**6. Real-time check.**
```bash
$B -b -P $H/render.py -- game/x.glb rg --engine eevee --views hero,top --sheet
~/projects/3d-modeling/tools/godot_check.sh game/x.glb        # must print IMPORT_ERRORS 0
```
- Compare `rg` with the Cycles `r` renders. Look for bake smears, seams, blotchy small parts, and texture blur on logos (make them bigger or give them more space).
- EEVEE shows polished metal darker than Cycles, because it reflects the light cards less. That's expected; a Godot scene with a ReflectionProbe and an environment HDRI does better.
- If a desktop session is logged in, also screenshot it in Godot: see `reference/kx90-gpu/godot/`.

**7. Final renders and handoff.**
- Final renders: `--res 1920 --samples 384`, studio and `--mood night`.
- Write a `README.md` with what the files are, the rebuild commands, and **honest known limits**: what a sharp eye still catches.
- Publish the results page (hero, real-time views, review log, limits) when the user wants to see it.

## CG tells (check every round; all were real defects on the GPU)
| Tell | Fix |
|---|---|
| Overexposed or flat lighting | Use the kit's rig as is; it is tuned. Change only `--glow`. |
| Metal looks grey and dead | It has nothing to reflect: the studio rig's reflector cards handle this. Don't remove them. |
| Blotchy or dirty metal | `base_var` ≤ 0.015, smudge ≤ 0.03 |
| A large flat panel reads as one plastic sheet | Break it up: layered plates, steps, grooves, a bright chamfered frame |
| A signature feature is hidden (fins behind rails) | Remove what hides it; the signature features must read in the hero shot |
| Identical clones | Mirror or rotate each copy differently |
| Mirrored text | Rotate about X, not Y |
| Kinked tubes | Exact arcs, not Bezier |
| Flat white light strip | Dark diffuser plus LED hotspots, lower glow |
| Procedural pattern looks like cracked tile | Straight, gated lines instead of Voronoi |
| Night shot washed in one colour | Floor only (no wall), weaker magenta |
| Tiny or blurry logo in the game file | Bigger logo; hidden-face UV shrink frees space |
| Smeared thin parts after the bake | Smaller cage, more samples |

## Blender 5.2 gotchas
- Run builds with `--factory-startup`. Fonts are in `/usr/share/fonts/noto/`.
- `cut()` applies the boolean immediately. Do all cuts **before** `finish()`, because modifiers stack.
- `rrect` with a radius of exactly h/2 makes duplicate vertices. Use `h/2*0.98`.
- `end_prism()` in the template builds parts on the end faces (a prism along X).
- Heavy GPU runs go under `systemd-run --user --scope -p MemoryMax=22G ...`. An uncapped run once let the out-of-memory killer end the session (31 GB RAM, RTX 2080 Super 8 GB).
