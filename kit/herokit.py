"""herokit.py: geometry helpers for hero hard-surface assets built in headless Blender (see ~/projects/3d-modeling/AGENTS.md).

Import from a build script run as:  blender -b --factory-startup -P build_x.py -- OUT.blend [--game]
    import sys, os; sys.path.insert(0, os.path.expanduser("~/projects/3d-modeling/kit"))
    import herokit as K
--game builds the low-poly from the same code: finish() keeps 1 segment on bevels >= 0.6 mm and drops smaller ones,
and K.NC (segments of big circles) halves. Skip text, tiny pads and other bake-only details with `if not K.LOW`.
Units are metres. Every helper returns the Blender object.
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector  # noqa: F401  (re-exported for build scripts)

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = ARGS[0] if ARGS else "/tmp/hero.blend"
LOW = "--game" in ARGS        # game mesh: fewer segments, small bevels/text/pads left to the baked normal map
NC = 64 if LOW else 128       # segments of big circles (use n=NC in cyl() for anything > ~3 cm across)
FONT_BOLD = "/usr/share/fonts/noto/NotoSans-Bold.ttf"
FONT_BLACK = "/usr/share/fonts/noto/NotoSans-BlackItalic.ttf"
if not os.path.exists(FONT_BLACK):
    FONT_BLACK = FONT_BOLD


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def link(obj, coll=None):
    (coll or bpy.context.scene.collection).objects.link(obj)
    return obj


def mesh_obj(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return link(bpy.data.objects.new(name, me))


def outline_prism(name, pts, z0, z1):
    """Extrude a 2D outline (CCW list of (x, y)) from z0 to z1 into a closed prism."""
    bm = bmesh.new()
    bot = [bm.verts.new((x, y, z0)) for x, y in pts]
    top = [bm.verts.new((x, y, z1)) for x, y in pts]
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    return mesh_obj(name, bm)


def rrect(w, h, r, cx=0.0, cy=0.0, seg=8):
    """Rounded-rectangle outline, CCW."""
    pts = []
    corners = ((cx + w / 2 - r, cy + h / 2 - r, 0), (cx - w / 2 + r, cy + h / 2 - r, 90),
               (cx - w / 2 + r, cy - h / 2 + r, 180), (cx + w / 2 - r, cy - h / 2 + r, 270))
    for ccx, ccy, a0 in corners:
        for k in range(seg + 1):
            a = math.radians(a0 + 90 * k / seg)
            pts.append((ccx + r * math.cos(a), ccy + r * math.sin(a)))
    return pts


def box(name, x0, x1, y0, y1, z0, z1):
    return outline_prism(name, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1)


def cyl(name, r, z0, z1, x=0.0, y=0.0, n=64):
    pts = [(x + r * math.cos(2 * math.pi * k / n), y + r * math.sin(2 * math.pi * k / n)) for k in range(n)]
    return outline_prism(name, pts, z0, z1)


def mod(o, kind, **kw):
    m = o.modifiers.new(kind.lower(), kind)
    for k, v in kw.items():
        setattr(m, k, v)
    return m


def apply_all(o):
    bpy.context.view_layer.objects.active = o
    for m in list(o.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)
    return o


def cut(o, *cutters, op="DIFFERENCE", keep=False):
    for c in cutters:
        m = mod(o, "BOOLEAN", operation=op, object=c, solver="EXACT")
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=m.name)
        if not keep:
            bpy.data.objects.remove(c)
    return o


def join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = name
    return o


def finish(o, bevel=0.0008, seg=3, angle=32, weighted=True, smooth=True, edge_slot=-1):
    """Bevel the hard edges and give the faces weighted normals: crisp panels with soft highlights on the edges.
    edge_slot: material slot for the bevel faces (machined parts: a polished diamond-cut chamfer)."""
    if LOW:
        bevel, seg = (bevel, 1) if bevel >= 0.0006 else (0.0, 0)
    if bevel:
        mod(o, "BEVEL", width=bevel, segments=seg, limit_method="ANGLE", angle_limit=math.radians(angle),
            miter_outer="MITER_ARC", profile=0.5, material=edge_slot)
    if weighted:
        mod(o, "WEIGHTED_NORMAL", keep_sharp=True, weight=100)
    if smooth:
        for p in o.data.polygons:
            p.use_smooth = True
    return o


def assign(o, *mats):
    o.data.materials.clear()
    for m in mats:
        o.data.materials.append(m)
    return o


def text(name, body, size, loc, rot=(0, 0, 0), extrude=0.0001, font=FONT_BOLD, align="CENTER", spacing=1.0):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = body
    cu.font = bpy.data.fonts.load(font, check_existing=True)
    cu.size = size
    cu.extrude = extrude
    cu.align_x = align
    cu.align_y = "CENTER"
    cu.space_character = spacing
    o = link(bpy.data.objects.new(name, cu))
    o.location = loc
    o.rotation_euler = rot
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.convert(target="MESH")
    o = bpy.context.view_layer.objects.active
    o.select_set(False)
    return o


def instance(src, name, loc, rot=(0, 0, 0)):
    o = link(bpy.data.objects.new(name, src.data))
    o.location = loc
    o.rotation_euler = rot
    for m in src.modifiers:                         # linked data, same modifier stack
        n = o.modifiers.new(m.name, m.type)
        for attr in ("width", "segments", "limit_method", "angle_limit", "keep_sharp", "weight", "thickness",
                     "offset", "levels", "render_levels", "miter_outer", "profile"):
            if hasattr(m, attr):
                setattr(n, attr, getattr(m, attr))
    return o


def save(root_name="ASSET", out=None):
    """Parent every top-level object to one empty, save the .blend and print the render-visible triangle count."""
    root = link(bpy.data.objects.new(root_name, None))
    for o in bpy.context.scene.objects:
        if o is not root and o.parent is None:
            o.parent = root
    out = os.path.abspath(out or OUT)
    bpy.ops.wm.save_as_mainfile(filepath=out)
    dg = bpy.context.evaluated_depsgraph_get()
    tris = sum(sum(len(p.vertices) - 2 for p in o.evaluated_get(dg).data.polygons)
               for o in bpy.context.scene.objects if o.type == "MESH" and not o.hide_render)
    print(f"HERO_SAVED {out} low={LOW} objects={len(bpy.context.scene.objects)} tris={tris}")
    return root


def hide_template(o):
    """Template objects used only for instance(): move out of view and out of renders and bakes."""
    o.location = (0.0, 0.0, -50.0)
    o.hide_render = True
    return o
