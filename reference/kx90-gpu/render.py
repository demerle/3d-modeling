"""render.py IN.blend OUT_DIR [--views hero,top,back,io,fan] [--res 1280] [--samples 128] [--mood studio|night]

Cycles (OptiX) product renders of the card: a seamless dark backdrop, a big softbox key, a strip rim light and a studio
HDRI for reflections; 'night' swaps in a dark scene with magenta/cyan practicals (the Cyberpunk-test look).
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
a.add_argument("--views", default="hero,top,back,io,fan")
a.add_argument("--res", type=int, default=1280)
a.add_argument("--samples", type=int, default=128)
a.add_argument("--mood", default="studio")
a.add_argument("--glow", type=float, default=None)
a.add_argument("--engine", default="cycles", help="cycles | eevee (real-time rasterizer: the game-engine proxy)")
args = a.parse_args(sys.argv[sys.argv.index("--") + 1:])
HDRI = os.path.expanduser("~/projects/3d-modeling/assets/studio_small_09_2k.hdr")

if args.blend.endswith(".glb"):        # the exported game file exactly as a game engine receives it
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=args.blend)
else:
    bpy.ops.wm.open_mainfile(filepath=args.blend)
sc = bpy.context.scene
root = bpy.data.objects.get("GPU")
if root is None:          # game export: one mesh, parent it to a stand-in root
    root = bpy.data.objects.new("GPU", None)
    sc.collection.objects.link(root)
    for o in list(sc.objects):
        if o.type == "MESH" and o.parent is None:
            o.parent = root
CENTER = Vector((0.0, 0.0640, 0.030))

# ---- engine
sc.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
for dev_type in ("OPTIX", "CUDA"):
    try:
        prefs.compute_device_type = dev_type
        prefs.get_devices()
        devs = [d for d in prefs.devices if d.type == dev_type]
        if devs:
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
for look in ("AgX - Medium High Contrast", "Medium High Contrast", "AgX - Base Contrast", "None"):
    try:
        sc.view_settings.look = look
        break
    except TypeError:
        continue
if args.engine == "eevee":
    sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items] else "BLENDER_EEVEE"
    ee = sc.eevee
    for attr, val in (("taa_render_samples", 64), ("use_shadows", True), ("use_raytracing", True),
                      ("shadow_ray_count", 2), ("shadow_step_count", 8), ("use_gtao", True), ("gtao_distance", 0.02)):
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


def area(name, loc, target, size, energy, color=(1, 1, 1), shape="RECTANGLE", size_y=None):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = shape
    ld.size = size
    if size_y:
        ld.size_y = size_y
    ld.energy = energy
    ld.color = color
    o = bpy.data.objects.new(name, ld)
    sc.collection.objects.link(o)
    o.location = loc
    d = Vector(target) - Vector(loc)
    o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return o


def backdrop(color, rough, wall=True):
    bpy.ops.mesh.primitive_plane_add(size=1)
    p = bpy.context.active_object
    p.name = "backdrop"
    me = p.data
    import bmesh
    bm = bmesh.new()
    # sweep: floor going back, curving up into a wall
    prof = []
    for i in range(24):
        t = i / 23
        ang = t * math.pi / 2
        prof.append((0.6 - 0.6 * math.sin(ang) if False else None))
    rows = []
    for i in range(33):
        t = i / 32
        if t < 0.6:
            y, z = -1.5 + 2.4 * (t / 0.6), 0.0
        else:
            ang = (t - 0.6) / 0.4 * math.pi / 2
            y, z = 0.9 + 0.5 * math.sin(ang), 0.5 - 0.5 * math.cos(ang)
            if t == 1.0:
                pass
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
    p.location = (0, 0, -0.0012)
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
    area("key_cyan", (0.60, -0.30, 0.22), CENTER, 0.30, 7, (0.10, 0.65, 1.0), size_y=0.06)
    area("rim_magenta", (-0.45, 0.55, 0.12), CENTER, 0.70, 5, (1.0, 0.08, 0.45), size_y=0.05)
    area("rim_magenta2", (0.50, 0.60, 0.10), CENTER, 0.40, 4, (0.85, 0.10, 1.0), size_y=0.04)
    area("top_soft", (0.0, 0.0, 0.9), CENTER, 0.8, 0.5, (0.75, 0.82, 1.0))
    glow = 3.0
else:
    bg.inputs["Strength"].default_value = 0.10
    backdrop((0.018, 0.018, 0.020), 0.45)
    area("key", (-0.45, -0.40, 0.70), CENTER, 0.9, 9, (1.0, 0.98, 0.95))
    area("fill", (0.60, -0.30, 0.25), CENTER, 0.6, 1.2, (0.92, 0.95, 1.0))
    area("rim", (0.10, 0.75, 0.30), CENTER, 1.2, 10, (1.0, 1.0, 1.0), size_y=0.12)
    # reflector cards: what polished and anodised metal mirrors (a metal part is only as good as what it reflects)
    area("reflector_top", (-0.25, 0.40, 0.55), CENTER, 0.9, 4, (1.0, 1.0, 1.0), size_y=0.22)
    area("strip_front", (0.05, -0.55, 0.18), CENTER, 1.4, 5, (1.0, 1.0, 1.0), size_y=0.04)
    glow = 2.5
if args.glow is not None:
    glow = args.glow
for m in bpy.data.materials:
    if m.node_tree and "glow" in m.node_tree.nodes:
        m.node_tree.nodes["glow"].outputs[0].default_value = glow

# ---- cameras
VIEWS = {   # location, look-at, lens mm
    "hero": ((0.36, -0.30, 0.36), CENTER + Vector((0.0, 0.0, 0.0)), 70),
    "top": ((0.05, 0.42, 0.20), CENTER + Vector((0.0, 0.05, 0.0)), 60),
    "back": ((0.28, -0.22, -0.30), CENTER, 70),
    "io": ((-0.36, -0.18, 0.22), CENTER + Vector((-0.12, 0.0, 0.0)), 80),
    "fan": ((0.12, -0.02, 0.22), Vector((0.103, 0.066, 0.046)), 90),
    "macro_end": ((-0.09, -0.07, 0.13), Vector((-0.150, 0.012, 0.054)), 100),
    "macro_edge": ((0.02, -0.12, 0.09), Vector((0.000, 0.004, 0.040)), 100),
}
os.makedirs(args.out, exist_ok=True)
for name in args.views.split(","):
    loc, tgt, lens = VIEWS[name]
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = 8.0 if name != "fan" else 5.6
    cam = bpy.data.objects.new(name, cd)
    sc.collection.objects.link(cam)
    cam.location = loc
    cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cd.dof.focus_distance = (Vector(tgt) - Vector(loc)).length
    if name == "back":    # look at the backplate: flip the card over instead of digging the camera under the floor
        root.rotation_euler = (math.pi, 0, 0)
        root.location = (0, 0.128, 0.061)
        cam.location = (0.30, -0.24, 0.34)
        cam.rotation_euler = (CENTER - cam.location).to_track_quat("-Z", "Y").to_euler()
        cd.dof.focus_distance = (CENTER - cam.location).length
    else:
        root.rotation_euler = (0, 0, 0)
        root.location = (0, 0, 0)
    sc.camera = cam
    sc.render.filepath = os.path.join(args.out, f"{name}.png")
    bpy.ops.render.render(write_still=True)
    print("RENDERED", sc.render.filepath, flush=True)
