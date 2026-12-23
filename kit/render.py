"""render.py IN(.blend|.glb) OUT_DIR [--views hero,front,side,top,back,under] [--res 1600] [--samples 256]
             [--mood studio|night] [--glow G] [--engine cycles|eevee] [--macro x,y,z[,dist]]... [--sheet]

Product renders of any asset (see ~/projects/3d-modeling/AGENTS.md). The lighting rig and cameras are the KX90 GPU's, scaled to the object's
bounding box, so a 5 cm part and a 2 m machine are framed and lit the same way. Convention: Z up, the object's front
faces -Y, it sits on the floor at its lowest point.
  studio: dark seamless backdrop, big softbox key, fill, strip rim, and two reflector cards (metal is only as good
          as what it reflects), AgX Medium High Contrast.
  night:  wet-black floor (no wall), cyan key, magenta rims: the neon/Cyberpunk test.
  --engine eevee renders in Blender's real-time rasterizer: open the exported .glb with it as the game-engine proxy.
  --macro=x,y,z[,dist] adds a close-up of that world point (metres) from dist (default 0.25 x size), seen from
          outside the object, front and above. Use the = form: a value starting with '-' is otherwise read as a flag.
  --sheet also writes OUT_DIR/sheet.jpg (all views tiled) for a one-image review.
"""
import argparse
import math
import os
import sys

import bpy
from mathutils import Vector

a = argparse.ArgumentParser()
a.add_argument("blend")
a.add_argument("out")
a.add_argument("--views", default="hero,front,side,top,back")
a.add_argument("--res", type=int, default=1600)
a.add_argument("--samples", type=int, default=256)
a.add_argument("--mood", default="studio")
a.add_argument("--glow", type=float, default=None)
a.add_argument("--engine", default="cycles")
a.add_argument("--macro", action="append", default=[])
a.add_argument("--sheet", action="store_true")
args = a.parse_args(sys.argv[sys.argv.index("--") + 1:])
HDRI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "studio_small_09_2k.hdr")

if args.blend.endswith(".glb"):        # the exported game file exactly as a game engine receives it
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.abspath(args.blend))
else:
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(args.blend))
sc = bpy.context.scene
for o in [o for o in sc.objects if o.type in ("LIGHT", "CAMERA")]:
    bpy.data.objects.remove(o)

# ---- one root over everything (for the 'under' flip), and the bounding box
root = bpy.data.objects.new("RENDER_ROOT", None)
sc.collection.objects.link(root)
for o in list(sc.objects):
    if o is not root and o.parent is None:
        o.parent = root
dg = bpy.context.evaluated_depsgraph_get()
pts = []
for o in sc.objects:
    if o.type == "MESH" and not o.hide_render:
        ev = o.evaluated_get(dg)
        mw = ev.matrix_world
        pts += [mw @ Vector(c) for c in ev.bound_box]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
CENTER = (lo + hi) / 2
SIZE = (hi - lo).length                  # bounding-box diagonal
S = SIZE / 0.355                         # scale relative to the GPU the rig was tuned on
print(f"RENDER bbox {tuple(round(v, 4) for v in (hi - lo))} diag={SIZE:.4f} scale={S:.3f}", flush=True)

# ---- engine
sc.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
for dev_type in ("OPTIX", "CUDA"):
    try:
        prefs.compute_device_type = dev_type
        prefs.get_devices()
        if any(d.type == dev_type for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == dev_type
            sc.cycles.device = "GPU"
            break
    except TypeError:
        continue
sc.cycles.samples = args.samples
sc.cycles.use_denoising = True
try:
    sc.cycles.denoiser = "OPTIX"
except TypeError:
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
sc.cycles.max_bounces = 12
sc.cycles.glossy_bounces = 8
sc.cycles.transmission_bounces = 8
sc.cycles.caustics_reflective = False
sc.cycles.caustics_refractive = False
sc.cycles.blur_glossy = 0.5
sc.render.film_transparent = False
sc.view_settings.view_transform = "AgX"
for look in ("AgX - Medium High Contrast", "Medium High Contrast", "None"):
    try:
        sc.view_settings.look = look
        break
    except TypeError:
        continue
if args.engine == "eevee":
    engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
    ee = sc.eevee
    for attr, val in (("taa_render_samples", 64), ("use_shadows", True), ("use_raytracing", True),
                      ("shadow_ray_count", 2), ("shadow_step_count", 8), ("use_gtao", True),
                      ("gtao_distance", 0.02 * S)):
        if hasattr(ee, attr):
            setattr(ee, attr, val)
    if hasattr(ee, "ray_tracing_method"):
        ee.ray_tracing_method = "SCREEN"
sc.render.resolution_x = args.res
sc.render.resolution_y = int(args.res * 9 / 16)

# ---- world
world = bpy.data.worlds.new("W")
sc.world = world
world.use_nodes = True
wn = world.node_tree
bg = wn.nodes["Background"]
env = wn.nodes.new("ShaderNodeTexEnvironment")
env.image = bpy.data.images.load(HDRI)
mp = wn.nodes.new("ShaderNodeMapping")
tc = wn.nodes.new("ShaderNodeTexCoord")
wn.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
wn.links.new(mp.outputs["Vector"], env.inputs["Vector"])
wn.links.new(env.outputs["Color"], bg.inputs["Color"])
mp.inputs["Rotation"].default_value = (0, 0, math.radians(110))


def area(name, rel, size, energy, color=(1, 1, 1), size_y=None):
    """Area light at CENTER + rel*S aimed at CENTER. Size scales by S, energy by S^2 (same look at any scale)."""
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "RECTANGLE"
    ld.size = size * S
    ld.size_y = (size_y or size) * S
    ld.energy = energy * S * S
    ld.color = color
    o = bpy.data.objects.new(name, ld)
    sc.collection.objects.link(o)
    o.location = CENTER + Vector(rel) * S
    o.rotation_euler = (CENTER - o.location).to_track_quat("-Z", "Y").to_euler()
    return o


def backdrop(color, rough, wall=True):
    """Seamless sweep: floor under the object curving up into a wall behind it (+Y)."""
    import bmesh
    me = bpy.data.meshes.new("backdrop")
    bm = bmesh.new()
    rows = []
    for i in range(33):
        t = i / 32
        if t < 0.6:
            y, z = -1.5 + 2.4 * (t / 0.6), 0.0
        else:
            ang = (t - 0.6) / 0.4 * math.pi / 2
            y, z = 0.9 + 0.5 * math.sin(ang), 0.5 - 0.5 * math.cos(ang)
        rows.append([bm.verts.new((x, y, z)) for x in (-1.5, 1.5)])
    rows.append([bm.verts.new((x, 1.4, 1.8)) for x in (-1.5, 1.5)])
    if not wall:
        rows = rows[:20]
    for i in range(len(rows) - 1):
        bm.faces.new((rows[i][0], rows[i][1], rows[i + 1][1], rows[i + 1][0]))
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    p = bpy.data.objects.new("backdrop", me)
    sc.collection.objects.link(p)
    p.scale = (S, S, S)
    p.location = (CENTER.x, CENTER.y, lo.z - 0.0012 * S)
    m = bpy.data.materials.new("backdrop")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    me.materials.append(m)
    return p


if args.mood == "night":
    bg.inputs["Strength"].default_value = 0.015
    backdrop((0.006, 0.006, 0.007), 0.18, wall=False)       # wet-black floor: it mirrors the neon
    area("key_cyan", (0.60, -0.36, 0.19), 0.30, 7, (0.10, 0.65, 1.0), size_y=0.06)
    area("rim_magenta", (-0.45, 0.49, 0.09), 0.70, 5, (1.0, 0.08, 0.45), size_y=0.05)
    area("rim_magenta2", (0.50, 0.54, 0.07), 0.40, 4, (0.85, 0.10, 1.0), size_y=0.04)
    area("top_soft", (0.0, -0.06, 0.87), 0.8, 0.5, (0.75, 0.82, 1.0))
    glow = 3.0
else:
    bg.inputs["Strength"].default_value = 0.10
    backdrop((0.018, 0.018, 0.020), 0.45)
    area("key", (-0.45, -0.46, 0.67), 0.9, 9, (1.0, 0.98, 0.95))
    area("fill", (0.60, -0.36, 0.22), 0.6, 1.2, (0.92, 0.95, 1.0))
    area("rim", (0.10, 0.69, 0.27), 1.2, 10, (1.0, 1.0, 1.0), size_y=0.12)
    area("reflector_top", (-0.25, 0.34, 0.52), 0.9, 4, (1.0, 1.0, 1.0), size_y=0.22)
    area("strip_front", (0.05, -0.61, 0.15), 1.4, 5, (1.0, 1.0, 1.0), size_y=0.04)
    glow = 2.5
if args.glow is not None:
    glow = args.glow
for m in bpy.data.materials:
    if m.node_tree and "glow" in m.node_tree.nodes:
        m.node_tree.nodes["glow"].outputs[0].default_value = glow
    if m.node_tree and args.blend.endswith(".glb"):          # game file: scale its baked emission the same way
        bs = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bs and bs.inputs["Emission Color"].links:
            bs.inputs["Emission Strength"].default_value = glow

# ---- cameras: direction from the centre, lens (mm); distance fits the bounding sphere in frame
VIEWS = {
    "hero": ((0.62, -0.62, 0.48), 70),
    "front": ((0.0, -1.0, 0.18), 70),
    "side": ((1.0, -0.12, 0.18), 70),
    "top": ((0.12, -0.35, 1.0), 60),
    "back": ((-0.62, 0.62, 0.42), 70),
    "under": ((0.62, -0.62, 0.48), 70),     # the object flipped over (shows its underside), framed like hero
}


def fit_distance(lens, fill=0.92):
    vfov = 2 * math.atan((36.0 * 9 / 16) / 2 / lens)
    return (SIZE / 2) / math.sin(vfov / 2) * fill


shots = [(v, *VIEWS[v]) for v in args.views.split(",") if v]
for i, spec in enumerate(args.macro):
    p = [float(x) for x in spec.split(",")]
    shots.append((f"macro{i + 1}", Vector(p[:3]), p[3] if len(p) > 3 else 0.25 * SIZE))
os.makedirs(args.out, exist_ok=True)
done = []
for shot in shots:
    name = shot[0]
    root.rotation_euler = (0, 0, 0)
    root.location = (0, 0, 0)
    if name.startswith("macro"):
        tgt, dist, lens = shot[1], shot[2], 60
        out_dir = tgt - CENTER
        out_dir = out_dir.normalized() if out_dir.length > 1e-6 else Vector((0, -1, 0))
        loc = tgt + (out_dir + Vector((0.25, -0.55, 0.65))).normalized() * dist     # from outside, front, above
    else:
        d, lens = Vector(shot[1]).normalized(), shot[2]
        tgt = CENTER.copy()
        if name == "under":     # rotate 180 deg about X: (x, y, z) -> (x, -y, -z), shifted back onto the floor
            root.rotation_euler = (math.pi, 0, 0)
            root.location = (0, 2 * CENTER.y, lo.z + hi.z)
        loc = tgt + d * fit_distance(lens)
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_start = 0.001 * S
    cd.clip_end = 100 * S
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = 11.0 if name.startswith("macro") else 8.0
    cd.dof.focus_distance = (tgt - loc).length
    cam = bpy.data.objects.new(name, cd)
    sc.collection.objects.link(cam)
    cam.location = loc
    cam.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam
    sc.render.filepath = os.path.join(args.out, f"{name}.png")
    bpy.ops.render.render(write_still=True)
    done.append(sc.render.filepath)
    print("RENDERED", sc.render.filepath, flush=True)

if args.sheet and done:
    imgs = [bpy.data.images.load(p) for p in done]
    import numpy as np
    w, h = imgs[0].size
    cols = 2 if len(imgs) > 1 else 1
    rows = (len(imgs) + cols - 1) // cols
    tw, th = w // 2, h // 2
    sheet = np.zeros((rows * th, cols * tw, 4), dtype=np.float32)
    for k, im in enumerate(imgs):
        px = np.empty(w * h * 4, dtype=np.float32)
        im.pixels.foreach_get(px)
        px = px.reshape(h, w, 4)[::2, ::2][:th, :tw]
        r_, c_ = rows - 1 - k // cols, k % cols          # Blender images are bottom-up
        sheet[r_ * th:(r_ + 1) * th, c_ * tw:(c_ + 1) * tw] = px
    out = bpy.data.images.new("sheet", cols * tw, rows * th)
    out.pixels.foreach_set(sheet.ravel())
    out.filepath_raw = os.path.join(args.out, "sheet.jpg")
    out.file_format = "JPEG"
    out.save()
    print("SHEET", out.filepath_raw, flush=True)
