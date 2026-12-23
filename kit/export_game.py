"""export_game.py HIGH.blend LOW.blend OUT_DIR --name NAME [--res 4096] [--samples 64] [--cage 0.0007] [--ray 0.0016]
                 [--shrink material=factor,...] [--emission 3]

Game export (see ~/projects/3d-modeling/AGENTS.md): bake the high-poly (bevels, screws, text, procedural PBR) onto the low-poly's UVs and
write OUT_DIR/NAME.glb that Godot imports as one material: base colour, normal (OpenGL, tangent space), ORM (AO,
roughness, metallic) and emission. Also writes the maps as PNG and NAME_game.blend.
  --cage   bake cage extrusion in metres: keep it under half the thinnest part (0.7 mm for 1.1 mm fan blades).
  --ray    max ray distance (about 2x cage).
  --shrink texel budget per material (name before any ".001"): big uniform surfaces need little texture space,
           e.g. --shrink raw_alu=0.18,nickel=0.6. Faces no ray can escape from get 0.08 automatically.

Bakes use the "emission trick" for base colour / roughness / metallic (each channel's node chain is routed into an
Emission shader and baked as EMIT, so metals keep their true base colour), selected-to-active from HIGH to LOW.
"""
import argparse
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

a = argparse.ArgumentParser()
a.add_argument("high")
a.add_argument("low")
a.add_argument("out")
a.add_argument("--res", type=int, default=4096)
a.add_argument("--samples", type=int, default=64)
a.add_argument("--name", required=True)
a.add_argument("--cage", type=float, default=0.0007)
a.add_argument("--ray", type=float, default=0.0016)
a.add_argument("--shrink", default="")
a.add_argument("--emission", type=float, default=3.0)
args = a.parse_args(sys.argv[sys.argv.index("--") + 1:])
os.makedirs(args.out, exist_ok=True)
RES = args.res
NAME = args.name


def log(*m):
    print("EXPORT", *m, flush=True)


def ctx_one(o):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o


def collapse(tag):
    """Every visible mesh in the scene (modifiers applied, parents cleared) joined into one object."""
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.hide_render and not o.get("done")]
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    bpy.ops.object.make_single_user(object=True, obdata=True)
    bpy.ops.object.convert(target="MESH")
    bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = tag
    o["done"] = True
    for x in [x for x in bpy.context.scene.objects if x.type == "MESH" and x.hide_render]:
        bpy.data.objects.remove(x)
    for x in [x for x in bpy.context.scene.objects if x.type == "EMPTY"]:
        bpy.data.objects.remove(x)
    return o


# ---------------------------------------------------------------- scene: LOW + HIGH
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(args.low))
low = collapse("ASSET_LOW")
with bpy.data.libraries.load(os.path.abspath(args.high)) as (src, dst):
    dst.objects = list(src.objects)
for o in dst.objects:
    if o is not None:
        bpy.context.scene.collection.objects.link(o)
high = collapse("ASSET_HIGH")
log("low tris", sum(len(p.vertices) - 2 for p in low.data.polygons), "high tris",
    sum(len(p.vertices) - 2 for p in high.data.polygons))

# ---------------------------------------------------------------- UVs on LOW
ctx_one(low)
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=math.radians(55), island_margin=0.0, area_weight=0.0, scale_to_bounds=False)
bpy.ops.object.mode_set(mode="OBJECT")
# texel budget: big uniform surfaces (fin plates, inner faces) get a small share of the atlas
SHRINK = {k: float(v) for k, v in (kv.split("=") for kv in args.shrink.split(",") if kv)}
uv = low.data.uv_layers.active.data
mat_names = [m.name.split(".")[0] for m in low.data.materials]


def hidden_faces(o, rays=40, reach=1.0):
    """Faces no ray can leave from (inner walls, board under the heatsink, backs of panels): they get almost no
    texture space. Rays: a fixed spread of directions over the face's hemisphere, from just above the face."""
    bvh = BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get())
    dirs = []
    g = math.pi * (3 - math.sqrt(5))
    for i in range(rays * 2):                      # Fibonacci sphere; keep the outward half per face
        y = 1 - 2 * (i + 0.5) / (rays * 2)
        r = math.sqrt(1 - y * y)
        dirs.append(Vector((math.cos(g * i) * r, y, math.sin(g * i) * r)))
    hid = set()
    for p in o.data.polygons:
        n = p.normal
        origin = p.center + n * 0.00005
        free = False
        for d in dirs:
            if d.dot(n) < 0.15:
                continue
            if bvh.ray_cast(origin, d, reach)[0] is None:
                free = True
                break
        if not free:
            hid.add(p.index)
    return hid


HID = hidden_faces(low)
log("hidden faces", len(HID), "of", len(low.data.polygons))
for p in low.data.polygons:
    f = 0.08 if p.index in HID else SHRINK.get(mat_names[p.material_index])
    if f:
        idx = list(p.loop_indices)
        cx = sum(uv[i].uv.x for i in idx) / len(idx)
        cy = sum(uv[i].uv.y for i in idx) / len(idx)
        for i in idx:
            uv[i].uv.x = cx + (uv[i].uv.x - cx) * f
            uv[i].uv.y = cy + (uv[i].uv.y - cy) * f
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.select_all(action="SELECT")
bpy.ops.uv.pack_islands(rotate=True, margin=0.0015)
bpy.ops.object.mode_set(mode="OBJECT")
log("uv packed")

# ---------------------------------------------------------------- bake setup
sc = bpy.context.scene
sc.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
for dt in ("OPTIX", "CUDA"):
    try:
        prefs.compute_device_type = dt
        prefs.get_devices()
        if any(d.type == dt for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == dt
            sc.cycles.device = "GPU"
            break
    except TypeError:
        pass
bk = sc.render.bake
bk.use_selected_to_active = True
bk.cage_extrusion = args.cage
bk.max_ray_distance = args.ray
bk.margin = 8
bk.target = "IMAGE_TEXTURES"

bake_mat = bpy.data.materials.new("ASSET_bake")
bake_mat.use_nodes = True
img_node = bake_mat.node_tree.nodes.new("ShaderNodeTexImage")
bake_mat.node_tree.nodes.active = img_node
low.data.materials.clear()
low.data.materials.append(bake_mat)
for p in low.data.polygons:
    p.material_index = 0


def principled(m):
    return next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m and m.node_tree else None


def route(channel):
    """Route one Principled input of every HIGH material into an Emission shader (returns undo info)."""
    undo = []
    for m in {s.material for s in high.material_slots if s.material}:
        nt = m.node_tree
        bs = principled(m)
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        old = out.inputs["Surface"].links[0].from_socket if out.inputs["Surface"].links else None
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Strength"].default_value = 1.0
        if channel == "emission":
            src = bs.inputs["Emission Color"]
            strength = bs.inputs["Emission Strength"]
            if strength.links:
                nt.links.new(strength.links[0].from_socket, em.inputs["Strength"])
            else:
                em.inputs["Strength"].default_value = strength.default_value
        else:
            src = bs.inputs[channel]
        if src.links:
            nt.links.new(src.links[0].from_socket, em.inputs["Color"])
        else:
            v = src.default_value
            em.inputs["Color"].default_value = (v, v, v, 1) if isinstance(v, float) else tuple(v)
        nt.links.new(em.outputs[0], out.inputs["Surface"])
        undo.append((nt, out, old, em))
    return undo


def unroute(undo):
    for nt, out, old, em in undo:
        nt.nodes.remove(em)
        if old is not None:
            nt.links.new(old, out.inputs["Surface"])


def bake(name, kind, colorspace="Non-Color", samples=None, channel=None, float_buf=False):
    img = bpy.data.images.new(name, RES, RES, alpha=False, float_buffer=float_buf)
    img.colorspace_settings.name = colorspace
    img_node.image = img
    sc.cycles.samples = samples or args.samples
    bpy.ops.object.select_all(action="DESELECT")
    high.select_set(True)
    low.select_set(True)
    bpy.context.view_layer.objects.active = low
    undo = route(channel) if channel else None
    if kind == "NORMAL":
        bk.normal_space = "TANGENT"
    bpy.ops.object.bake(type=kind)
    if undo:
        unroute(undo)
    img.filepath_raw = os.path.join(args.out, f"{name}.png")
    img.file_format = "PNG"
    img.save()
    log("baked", name)
    return img


# glow at 1: the emission map holds colour x LED pattern in 0..1; Godot's emission energy scales it
for m in bpy.data.materials:
    if m.node_tree and "glow" in m.node_tree.nodes:
        m.node_tree.nodes["glow"].outputs[0].default_value = 1.0

albedo = bake(f"{NAME}_albedo", "EMIT", "sRGB", channel="Base Color", samples=max(args.samples, 128))
rough = bake(f"{NAME}_rough", "EMIT", channel="Roughness", samples=max(args.samples, 128))
metal = bake(f"{NAME}_metal", "EMIT", channel="Metallic", samples=16)
emit = bake(f"{NAME}_emission", "EMIT", "sRGB", channel="emission", samples=16)
normal = bake(f"{NAME}_normal", "NORMAL", samples=32)
ao = bake(f"{NAME}_ao", "AO", samples=128)


def px(img):
    a_ = np.empty(RES * RES * 4, dtype=np.float32)
    img.pixels.foreach_get(a_)
    return a_.reshape(RES, RES, 4)


orm = np.ones((RES, RES, 4), dtype=np.float32)
orm[..., 0] = px(ao)[..., 0]
orm[..., 1] = px(rough)[..., 0]
orm[..., 2] = px(metal)[..., 0]
orm_img = bpy.data.images.new(f"{NAME}_orm", RES, RES, alpha=False)
orm_img.colorspace_settings.name = "Non-Color"
orm_img.pixels.foreach_set(orm.ravel())
orm_img.filepath_raw = os.path.join(args.out, f"{NAME}_orm.png")
orm_img.file_format = "PNG"
orm_img.save()
log("orm packed")

# ---------------------------------------------------------------- final material + export
bpy.data.objects.remove(high)
m = bpy.data.materials.new(NAME)
m.use_nodes = True
m.use_backface_culling = True
nt = m.node_tree
bs = nt.nodes["Principled BSDF"]
L = nt.links


def tex(img, cs):
    n = nt.nodes.new("ShaderNodeTexImage")
    n.image = img
    img.colorspace_settings.name = cs
    return n


t_al = tex(albedo, "sRGB")
L.new(t_al.outputs["Color"], bs.inputs["Base Color"])
t_orm = tex(orm_img, "Non-Color")
sep = nt.nodes.new("ShaderNodeSeparateColor")
L.new(t_orm.outputs["Color"], sep.inputs["Color"])
L.new(sep.outputs["Green"], bs.inputs["Roughness"])
L.new(sep.outputs["Blue"], bs.inputs["Metallic"])
t_n = tex(normal, "Non-Color")
nm = nt.nodes.new("ShaderNodeNormalMap")
L.new(t_n.outputs["Color"], nm.inputs["Color"])
L.new(nm.outputs["Normal"], bs.inputs["Normal"])
t_e = tex(emit, "sRGB")
L.new(t_e.outputs["Color"], bs.inputs["Emission Color"])
bs.inputs["Emission Strength"].default_value = args.emission
# occlusion for glTF: the exporter reads a group named "glTF Material Output"
grp = bpy.data.node_groups.get("glTF Material Output") or bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
if not grp.interface.items_tree:
    grp.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
gn = nt.nodes.new("ShaderNodeGroup")
gn.node_tree = grp
L.new(sep.outputs["Red"], gn.inputs["Occlusion"])
low.data.materials.clear()
low.data.materials.append(m)
low.name = NAME
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(args.out, f"{NAME}_game.blend"))
ctx_one(low)
bpy.ops.export_scene.gltf(filepath=os.path.join(args.out, f"{NAME}.glb"), export_format="GLB", use_selection=True,
                          export_image_format="WEBP", export_image_quality=92, export_tangents=True,
                          export_apply=True)
log("glb", os.path.join(args.out, f"{NAME}.glb"))
