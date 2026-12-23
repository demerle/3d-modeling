"""build_gpu.py OUT.blend — a 3-fan graphics card (fictional "KESTREL KX90"), built from measurements in headless Blender.

Units are metres. Card frame: X along the length (I/O bracket at -X), Y across the height (PCIe fingers at -Y, power
connector at +Y), Z through the thickness (backplate at z=0, fans face +Z). Overall ~ 322 x 135 x 62 mm (3-slot).
Every hard edge is bevelled (light catches edges: the strongest realism cue at game distances), and each part gets a
physical material from materials.py.
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import materials as MT  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = ARGS[0] if ARGS else "/tmp/gpu.blend"
LOW = "--game" in ARGS        # game mesh: fewer segments, small bevels/text/pads left to the baked normal map
NC = 64 if LOW else 128       # segments of the big circles
FONT_BOLD = "/usr/share/fonts/noto/NotoSans-Bold.ttf"
FONT_BLACK = "/usr/share/fonts/noto/NotoSans-BlackItalic.ttf"
if not os.path.exists(FONT_BLACK):
    FONT_BLACK = FONT_BOLD

FAN_X = (-0.1030, 0.0, 0.1030)
FAN_Y = 0.0665
FAN_R_OPEN = 0.0466                     # shroud opening
BLADE_TIP = 0.0446
HUB_R = 0.0172


# ------------------------------------------------------------------ helpers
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


# ------------------------------------------------------------------ parts
def backplate():
    pts = rrect(0.3165, 0.1300, 0.006, cx=0.0, cy=0.0660)
    bp = outline_prism("backplate", pts, 0.0, 0.0024)
    # flow-through window behind the fin stack past the PCB, and a long vent slot
    win = outline_prism("c_win", rrect(0.050, 0.086, 0.008, cx=0.1240, cy=0.0660), -0.01, 0.01)
    # recessed design channel (stamped line) along the length
    ch1 = box("c_ch1", -0.150, 0.088, 0.0175, 0.0195, 0.0018, 0.01)
    ch2 = box("c_ch2", -0.150, 0.060, 0.1125, 0.1145, 0.0018, 0.01)
    cut(bp, win, ch1, ch2)
    # bead-blasted panel inset around the core
    finish(bp, bevel=0.0007, seg=1, edge_slot=1)
    return bp


def pcb():
    body = outline_prism("pcb", [(-0.1585, 0.0035), (0.0905, 0.0035), (0.0905, 0.1235), (-0.1585, 0.1235)], 0.0034, 0.0050)
    tab = box("pcb_tab", -0.1270, -0.0390, -0.0080, 0.0040, 0.0034, 0.0050)
    body = cut(body, tab, op="UNION")
    notch = box("c_notch", -0.1155, -0.1135, -0.0100, -0.0005, 0.0, 0.01)
    cut(body, notch)
    finish(body, bevel=0.0002, seg=1)
    # gold fingers, both faces: 11 + 71 contacts at 1.0 mm pitch (x16 slot)
    pads = []
    for zf, z0, z1 in (("f", 0.00500, 0.00512), ("b", 0.00328, 0.00340)):
        for x0, n in ((-0.1262, 11), (-0.1128, 72)):
            p = box(f"pad_{zf}{x0}", x0, x0 + 0.0007, -0.0076, -0.0016, z0, z1)
            mod(p, "ARRAY", count=n, use_relative_offset=False, use_constant_offset=True,
                constant_offset_displace=(0.0010, 0, 0))
            apply_all(p)
            pads.append(p)
    fingers = join(pads, "pcie_fingers")
    # components peeking out at the edges: capacitors and chokes along the top edge
    comps = []
    for i in range(10):
        x = -0.135 + i * 0.0095
        comps.append(cyl(f"cap{i}", 0.0028, 0.0050, 0.0080, x=x, y=0.1180, n=10 if LOW else 24))
    caps = join(comps, "caps")
    finish(caps, bevel=0.0003, seg=2)
    return body, fingers, caps


def fin_stack():
    """Aluminium fins (0.4 mm at 2.0 mm pitch) as array plates; alternate fins 2 mm shorter at both edges (the
    staggered comb a real stack shows), taller past the PCB (flow-through)."""
    parts = []
    spec = ((-0.1520, 0.0594, 0.0086, 0.1255), (0.0620, 0.0886, 0.0086, 0.1150),
            (0.0926, 0.1555, 0.0034, 0.1255))
    pitch = 0.0020
    for i, (x0, x1, z0, ytop) in enumerate(spec):
        n = int((x1 - x0) / (2 * pitch))
        for k, (ya, yb) in enumerate(((0.0062, ytop), (0.0082, ytop - 0.0020))):
            f = box(f"fin{i}{k}", x0 + k * pitch, x0 + k * pitch + 0.0004, ya, yb, z0, 0.0384)
            mod(f, "ARRAY", count=n, use_relative_offset=False, use_constant_offset=True,
                constant_offset_displace=(2 * pitch, 0, 0))
            apply_all(f)
            parts.append(f)
    fins = join(parts, "fins")
    # base plate / vapour chamber under the core
    base = box("vc_base", -0.085, 0.005, 0.030, 0.103, 0.0052, 0.0086)
    finish(base, bevel=0.0005, seg=2)
    return fins, base


def heatpipes():
    """Nickel-plated 6 mm heat pipes: U-bends standing out of the top and bottom edges of the fin stack."""
    curves = []
    def pipe(name, pts, r=0.0030):
        cu = bpy.data.curves.new(name, "CURVE")
        cu.dimensions = "3D"
        cu.bevel_depth = r
        cu.bevel_resolution = 2 if LOW else 6
        cu.use_fill_caps = True
        sp = cu.splines.new("BEZIER")
        sp.bezier_points.add(len(pts) - 1)
        for bp_, (co, hl, hr) in zip(sp.bezier_points, pts):
            bp_.co = co
            bp_.handle_left = hl
            bp_.handle_right = hr
        sp.resolution_u = 16
        o = link(bpy.data.objects.new(name, cu))
        return o

    def u_bend(name, x, z1, z2, y_in, y_out, up=True):
        s_ = 1 if up else -1
        R = (z2 - z1) / 2
        zc = (z1 + z2) / 2
        pts = [Vector((x, y_in, z1))]
        nk = 10 if LOW else 24
        for k in range(nk + 1):                            # half circle from z1 over the top to z2
            a = math.pi * k / nk
            pts.append(Vector((x, y_out + s_ * R * math.sin(a), zc - R * math.cos(a))))
        pts.append(Vector((x, y_in, z2)))
        cu = bpy.data.curves.new(name, "CURVE")
        cu.dimensions = "3D"
        cu.bevel_depth = 0.0030
        cu.bevel_resolution = 2 if LOW else 6
        cu.use_fill_caps = True
        sp = cu.splines.new("POLY")
        sp.points.add(len(pts) - 1)
        for p_, co in zip(sp.points, pts):
            p_.co = (*co, 1.0)
        return link(bpy.data.objects.new(name, cu))

    xs_top = (-0.118, -0.098, -0.078, -0.020, 0.000, 0.020)
    for i, x in enumerate(xs_top):
        curves.append(u_bend(f"hp_t{i}", x, 0.0128, 0.0300, 0.060, 0.1255, up=True))
    for i, x in enumerate((-0.108, -0.088, 0.010)):
        curves.append(u_bend(f"hp_b{i}", x, 0.0128, 0.0300, 0.070, 0.0062, up=False))
    objs = []
    for c in curves:
        bpy.context.view_layer.objects.active = c
        c.select_set(True)
        bpy.ops.object.convert(target="MESH")
        objs.append(bpy.context.view_layer.objects.active)
        bpy.ops.object.select_all(action="DESELECT")
    hp = join(objs, "heatpipes")
    for p in hp.data.polygons:
        p.use_smooth = True
    return hp


def shroud():
    """Outer shroud: one shell with three fan openings, top/bottom skirts and end caps; then the metal armour frame."""
    outer = outline_prism("shroud", rrect(0.3225, 0.1350, 0.0105, cx=0.0005, cy=0.0660), 0.0378, 0.0540)
    inner = outline_prism("c_inner", rrect(0.3165, 0.1290, 0.0080, cx=0.0005, cy=0.0660), 0.0300, 0.0512)
    holes = [cyl(f"c_fan{i}", FAN_R_OPEN, 0.040, 0.060, x=x, y=FAN_Y, n=NC) for i, x in enumerate(FAN_X)]
    cut(outer, inner, *holes)
    # stepped ring recess round each opening (the fan "bezel" the light ring sits in)
    for i, x in enumerate(FAN_X):
        ring = cyl(f"c_step{i}", FAN_R_OPEN + 0.0030, 0.0532, 0.060, x=x, y=FAN_Y, n=NC)
        cut(outer, ring)
    # light-bar channel along the top edge, and the 16-pin power connector notch
    lb = box("c_lightbar", -0.122, 0.040, 0.1310, 0.140, 0.0418, 0.0508)
    pw = box("c_power", 0.0600, 0.0900, 0.1200, 0.140, 0.0360, 0.0470)
    # panel-line grooves (0.5 mm) across the front: tooling lines a moulded shroud has
    grooves = []
    for (x, ang) in ((-0.155, 64), (0.150, -64), (-0.052, 90), (0.052, 90)):
        g = box(f"c_g{x}", -0.0004, 0.0004, -0.090, 0.090, 0.0535, 0.060)
        g.rotation_euler = (0, 0, math.radians(ang - 90))
        g.location = (x, FAN_Y, 0)
        bpy.context.view_layer.objects.active = g
        g.select_set(True)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=False)
        g.select_set(False)
        grooves.append(g)
    cut(outer, lb, pw, *grooves)
    finish(outer, bevel=0.0009, seg=3, angle=30)

    # armour (machined aluminium): a perimeter band plus angular bridges between the fans, so the dark moulded
    # shroud shows between metal parts; every chamfer is a separate polished diamond-cut face
    band = outline_prism("armor", rrect(0.3195, 0.1320, 0.0095, cx=0.0005, cy=0.0660), 0.0540, 0.0562)
    inner_b = outline_prism("c_band", rrect(0.3005, 0.1150, 0.0060, cx=0.0005, cy=0.0660), 0.050, 0.070)
    cut(band, inner_b)
    bridges = []
    for bx in (-0.0515, 0.0515):
        pts = [(bx - 0.0140, 0.0020), (bx + 0.0140, 0.0020), (bx + 0.0055, 0.0665), (bx + 0.0140, 0.1300),
               (bx - 0.0140, 0.1300), (bx - 0.0055, 0.0665)]
        bridges.append(outline_prism(f"bridge{bx}", pts, 0.0540, 0.0566))
    for ex, sgn in ((-0.1595, 1), (0.1605, -1)):         # end blades: angled plates at both card ends
        pts = [(ex, 0.0060), (ex + sgn * 0.0150, 0.0060), (ex + sgn * 0.0080, 0.0665), (ex + sgn * 0.0150, 0.1260),
               (ex, 0.1260)]
        if sgn < 0:
            pts = list(reversed(pts))
        bridges.append(outline_prism(f"endplate{ex}", pts, 0.0540, 0.0566))
    cut(band, *bridges, op="UNION")
    big = [cyl(f"c_big{i}", FAN_R_OPEN + 0.0052, 0.050, 0.070, x=x, y=FAN_Y, n=NC) for i, x in enumerate(FAN_X)]
    # V-notches in the long rails break the outline the way moulded/machined designs do
    notches = []
    for nx in (-0.1030, 0.0, 0.1030):
        for ny, sgn in ((0.0, 1), (0.1320, -1)):
            pts = [(nx - 0.016, ny - sgn * 0.002), (nx + 0.016, ny - sgn * 0.002), (nx + 0.008, ny + sgn * 0.0045),
                   (nx - 0.008, ny + sgn * 0.0045)]
            if sgn < 0:
                pts = list(reversed(pts))
            notches.append(outline_prism(f"c_v{nx}{ny}", pts, 0.050, 0.070))
    cut(band, *big, *notches)
    fr = band
    finish(fr, bevel=0.0009, seg=1, angle=30, edge_slot=1)

    # light ring in each bezel step, and the light-bar diffuser
    rings = []
    for i, x in enumerate(FAN_X):
        r_o = cyl(f"ring{i}", FAN_R_OPEN + 0.0026, 0.0526, 0.0531, x=x, y=FAN_Y, n=NC)
        r_i = cyl(f"c_ri{i}", FAN_R_OPEN + 0.0010, 0.050, 0.060, x=x, y=FAN_Y, n=NC)
        cut(r_o, r_i)
        rings.append(r_o)
    light_rings = join(rings, "light_rings")
    diffuser = box("lightbar", -0.1215, 0.0395, 0.1300, 0.1342, 0.0420, 0.0506)
    finish(diffuser, bevel=0.0004, seg=2)
    return outer, fr, light_rings, diffuser


def fan(cx, mirror=False, spin=0.0):
    """One 92 mm fan: 11 swept, pitched blades joined by an outer ring, a hub with a cap, three motor struts.
    mirror: counter-rotating fan (real 3-fan cards spin the middle one the other way, so its blades are mirrored);
    spin: resting angle, so the three fans are not clones."""
    zc = 0.0460
    blades = []
    nb = 11
    nu, nv = (6, 4) if LOW else (10, 7)
    for b in range(nb):
        bm = bmesh.new()
        th0 = 2 * math.pi * b / nb + spin
        grid = []
        for iu in range(nu + 1):
            t = iu / nu
            r = HUB_R - 0.0004 + (BLADE_TIP + 0.0006 - HUB_R) * t
            chord = 0.43 + 0.05 * t                           # angular width
            sweep = 0.38 * t ** 1.4                           # forward sweep
            depth = 0.0095 - 0.0040 * t                       # axial depth (pitch)
            row = []
            for iv in range(nv + 1):
                v = iv / nv
                th = th0 + sweep + chord * (v - 0.5)
                z = zc + (v - 0.5) * depth + 0.0012 * math.sin(math.pi * v) * (0.6 + 0.4 * t)   # camber
                row.append(bm.verts.new((cx + r * math.cos(th), FAN_Y + r * math.sin(th), z)))
            grid.append(row)
        for iu in range(nu):
            for iv in range(nv):
                bm.faces.new((grid[iu][iv], grid[iu][iv + 1], grid[iu + 1][iv + 1], grid[iu + 1][iv]))
        o = mesh_obj(f"blade{b}", bm)
        blades.append(o)
    bl = join(blades, f"blades_{cx:+.3f}")
    if mirror:
        for v in bl.data.vertices:
            v.co.x = 2 * cx - v.co.x
        bm = bmesh.new(); bm.from_mesh(bl.data)
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
        bm.to_mesh(bl.data); bm.free()
    mod(bl, "SOLIDIFY", thickness=0.0011, offset=0.0)
    if not LOW:
        mod(bl, "SUBSURF", levels=1, render_levels=2)
    apply_all(bl)
    for p in bl.data.polygons:
        p.use_smooth = True
    # outer ring joining the blade tips (keeps the tips from flexing; reads instantly as a modern GPU fan)
    ring = cyl(f"fring{cx}", BLADE_TIP + 0.0012, zc - 0.0042, zc + 0.0040, x=cx, y=FAN_Y, n=NC)
    ring_in = cyl(f"c_fr{cx}", BLADE_TIP + 0.0002, zc - 0.006, zc + 0.006, x=cx, y=FAN_Y, n=NC)
    cut(ring, ring_in)
    finish(ring, bevel=0.0003, seg=2)
    # hub: drum + domed cap + sticker
    hub = cyl(f"hub{cx}", HUB_R, zc - 0.0052, zc + 0.0045, x=cx, y=FAN_Y, n=32 if LOW else 96)
    finish(hub, bevel=0.0012, seg=4, angle=40)
    sticker = cyl(f"sticker{cx}", HUB_R - 0.0026, zc + 0.0045, zc + 0.00462, x=cx, y=FAN_Y, n=32 if LOW else 96)
    finish(sticker, bevel=0.0001, seg=1)
    # motor struts behind the blades
    struts = []
    for k in range(3):
        a = math.radians(90 + 120 * k)
        s = box(f"strut{cx}{k}", 0.0, BLADE_TIP + 0.002, -0.0022, 0.0022, zc - 0.0090, zc - 0.0068)
        s.rotation_euler = (0, 0, a)
        s.location = (cx, FAN_Y, 0)
        bpy.context.view_layer.objects.active = s
        s.select_set(True)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=False)
        s.select_set(False)
        struts.append(s)
    motor = cyl(f"motor{cx}", 0.0140, zc - 0.0095, zc - 0.0050, x=cx, y=FAN_Y, n=24 if LOW else 64)
    st = join(struts + [motor], f"struts{cx}")
    finish(st, bevel=0.0004, seg=2)
    return bl, ring, hub, sticker, st


def bracket():
    """Steel I/O bracket (3-slot), with 3 DisplayPort + 1 HDMI and a hex vent field."""
    X0, T = -0.1640, 0.0009
    plate = box("bracket", X0, X0 + T, -0.0040, 0.1210, -0.0010, 0.0590)
    # ports in a row along Y, just above the PCB (first slot)
    ports, shells = [], []
    for k, (kind, y) in enumerate((("dp", 0.0170), ("dp", 0.0380), ("hdmi", 0.0600), ("dp", 0.0820))):
        w, h = (0.0168, 0.0058) if kind == "dp" else (0.0152, 0.0060)
        hole = box(f"c_port{k}", X0 - 0.01, X0 + 0.01, y - w / 2, y + w / 2, 0.0090 - h / 2, 0.0090 + h / 2)
        ports.append(hole)
        sh = box(f"shell{k}", X0 + T, X0 + T + 0.0150, y - w / 2 - 0.0004, y + w / 2 + 0.0004,
                 0.0090 - h / 2 - 0.0004, 0.0090 + h / 2 + 0.0004)
        sh_in = box(f"c_shin{k}", X0 - 0.01, X0 + T + 0.0140, y - w / 2, y + w / 2, 0.0090 - h / 2, 0.0090 + h / 2)
        cut(sh, sh_in)
        tongue = box(f"tongue{k}", X0 + T + 0.0030, X0 + T + 0.0145, y - w / 2 + 0.0020, y + w / 2 - 0.0020,
                     0.0090 - 0.0009, 0.0090 + 0.0009)
        shells.append(sh)
        shells.append(tongue)
    # hex vent field over slots 2 and 3
    hexes = []
    r = 0.0026
    for row in range(8):
        for col in range(13):
            y = 0.0060 + col * 0.0086 + (0.0043 if row % 2 else 0)
            z = 0.0215 + row * 0.0047
            if y > 0.1120 or z > 0.0555:
                continue
            pts = [(y + r * math.cos(math.radians(30 + 60 * k)), z + r * math.sin(math.radians(30 + 60 * k))) for k in range(6)]
            hx = outline_prism(f"hx{row}{col}", pts, X0 - 0.01, X0 + 0.01)
            for v in hx.data.vertices:                    # prism built in (y, z, x): swap into card frame
                a, b, c = v.co
                v.co = Vector((c, a, b))
            hexes.append(hx)
    hexes = join(hexes, "c_hex")
    cut(plate, *ports, hexes)
    # top tab (bent 90 deg) with the case-screw slot, and the bottom tongue
    tab = box("bracket_tab", X0 - 0.0100, X0 + T, 0.1210, 0.1219, -0.0010, 0.0590)
    slot = box("c_tabslot", X0 - 0.0075, X0 - 0.0035, 0.115, 0.125, 0.0080, 0.0130)
    slot2 = box("c_tabslot2", X0 - 0.0075, X0 - 0.0035, 0.115, 0.125, 0.0280, 0.0330)
    slot3 = box("c_tabslot3", X0 - 0.0075, X0 - 0.0035, 0.115, 0.125, 0.0480, 0.0530)
    cut(tab, slot, slot2, slot3)
    plate = join([plate, tab], "bracket")
    finish(plate, bevel=0.0003, seg=2, angle=40)
    tongue = box("bracket_tongue", X0, X0 + T, -0.0160, -0.0040, 0.0050, 0.0110)
    finish(tongue, bevel=0.0002, seg=1)
    sh = join(shells, "port_shells")
    finish(sh, bevel=0.0002, seg=1)
    return plate, tongue, sh


def power_connector():
    """12V-2x6 (16-pin) header standing on the PCB's top edge, opening toward +Y."""
    x0, x1 = 0.0645, 0.0855
    housing = box("pwr_housing", x0, x1, 0.1150, 0.1300, 0.0050, 0.0170)
    pins = []
    for i in range(6):
        for j in range(2):
            x = x0 + 0.0022 + i * 0.0030
            z = 0.0085 + j * 0.0042
            pins.append(box(f"c_pin{i}{j}", x, x + 0.0024, 0.1220, 0.140, z - 0.0016, z + 0.0016))
    for i in range(4):
        x = x0 + 0.0030 + i * 0.0040
        pins.append(box(f"c_sp{i}", x, x + 0.0016, 0.1260, 0.140, 0.0148, 0.0160))
    cut(housing, *pins)
    finish(housing, bevel=0.0003, seg=2)
    return housing


def screw_src():
    head = cyl("screw", 0.0024, 0.0, 0.0011, n=12 if LOW else 48)
    cross = [box("c_x1", -0.0013, 0.0013, -0.00032, 0.00032, 0.0005, 0.002),
             box("c_x2", -0.00032, 0.00032, -0.0013, 0.0013, 0.0005, 0.002)]
    cut(head, *cross)
    finish(head, bevel=0.00035, seg=3, angle=40)
    return head


def hex_screw_src():
    head = cyl("hexscrew", 0.0021, 0.0, 0.0009, n=12 if LOW else 48)
    sock = cyl("c_hex", 0.00085, 0.0004, 0.002, n=6)
    cut(head, sock)
    finish(head, bevel=0.0003, seg=3, angle=40)
    return head


def labels():
    """Brand text: light-bar wordmark, backplate emboss, fan-hub caps, side model number."""
    out = []
    # wordmark printed on the light-bar diffuser (dark ink over the glow)
    t = text("lb_text", "KESTREL", 0.0058, (-0.041, 0.1343, 0.0463), rot=(math.radians(-90), math.radians(180), 0),
             extrude=0.00006, font=FONT_BLACK, spacing=1.25)
    out.append(("ink_dark", t))
    # backplate: embossed brand + model and a small spec line
    t = text("bp_brand", "KESTREL", 0.0140, (-0.040, 0.0660, -0.00010), rot=(math.radians(180), 0, 0),
             extrude=0.00012, font=FONT_BLACK, spacing=1.2)
    out.append(("emboss", t))
    t = text("bp_model", "KX90  TRINITY  24G", 0.0042, (-0.040, 0.0795, -0.00005), rot=(math.radians(180), 0, 0),
             extrude=0.00004, font=FONT_BOLD, spacing=1.35)
    out.append(("ink_light", t))
    # hub caps
    for x in FAN_X:
        t = text(f"hub_logo{x}", "K", 0.0160, (x, FAN_Y, 0.05068), extrude=0.00005, font=FONT_BLACK)
        out.append(("ink_light", t))
    # model badge on the armour near the bracket end
    t = text("front_model", "KX90", 0.0042, (-0.1330, 0.0042, 0.05625), rot=(0, 0, math.radians(0)),
             extrude=0.00008, font=FONT_BLACK, spacing=1.2)
    out.append(("ink_light", t))
    return out


# ------------------------------------------------------------------ build
def main():
    reset()
    mats = MT.build_all()
    bp = assign(backplate(), mats["backplate"], mats["diamond"])
    board, fingers, caps = pcb()
    assign(board, mats["pcb"]); assign(fingers, mats["gold"]); assign(caps, mats["cap"])

    fins, base = fin_stack()
    assign(fins, mats["fins"]); assign(base, mats["nickel"])
    assign(heatpipes(), mats["nickel"])
    sh, armor, rings, diff = shroud()
    assign(sh, mats["shroud"]); assign(armor, mats["armor"], mats["diamond"]); assign(rings, mats["light"]); assign(diff, mats["light"])
    for x, mir, spin in zip(FAN_X, (False, True, False), (0.0, 0.21, 0.37)):
        bl, ring, hub, stk, st = fan(x, mirror=mir, spin=spin)
        assign(bl, mats["blade"]); assign(ring, mats["blade"]); assign(hub, mats["hub"])
        assign(stk, mats["sticker"]); assign(st, mats["shroud"])
    plate, tongue, shells = bracket()
    assign(plate, mats["bracket"]); assign(tongue, mats["bracket"]); assign(shells, mats["port"])
    assign(power_connector(), mats["connector"])
    src = assign(screw_src(), mats["screw"])
    hexsrc = assign(hex_screw_src(), mats["screw"])
    spots = [(-0.040 + dx, 0.0660 + dy) for dx in (-0.031, 0.031) for dy in (-0.031, 0.031)]
    spots += [(-0.152, 0.010), (-0.152, 0.122), (0.150, 0.010), (0.150, 0.122), (0.060, 0.010), (0.060, 0.122),
              (-0.090, 0.012), (-0.090, 0.120)]
    for i, (x, y) in enumerate(spots):
        instance(src, f"screw{i}", (x, y, 0.0), rot=(math.pi, 0, 0))     # heads on the backplate's outer face
    for i, (x, y) in enumerate([(bx, by) for bx in (-0.0515, 0.0515) for by in (0.0080, 0.1240)] +
                               [(-0.1530, 0.0140), (-0.1530, 0.1180), (0.1540, 0.0140), (0.1540, 0.1180)]):
        instance(hexsrc, f"fscrew{i}", (x, y, 0.0563))
    hexsrc.location = (0.0, 0.0, -50)
    hexsrc.hide_render = True
    src.location = (0.0, 0.0, -50)                                       # template out of view
    src.hide_render = True
    if not LOW:
        for kind, o in labels():
            assign(o, mats[kind])
    # tidy: everything under one parent empty at the card's base centre
    root = link(bpy.data.objects.new("GPU", None))
    for o in bpy.context.scene.objects:
        if o is not root and o.parent is None:
            o.parent = root
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(OUT))
    dg = bpy.context.evaluated_depsgraph_get()
    tris = sum(sum(len(p.vertices) - 2 for p in o.evaluated_get(dg).data.polygons)
               for o in bpy.context.scene.objects if o.type == "MESH" and not o.hide_render)
    print(f"GPU_SAVED {OUT} objects={len(bpy.context.scene.objects)} tris={tris}")


main()
