"""matlib.py: layered procedural PBR for hero assets (Cycles), baked to textures by export_game.py. See ~/projects/3d-modeling/AGENTS.md.

pbr() builds one Principled BSDF with what real manufactured surfaces have and CG usually lacks: low-frequency base
colour variation (keep base_var <= 0.02), roughness variation, micro bump (bead-blast / moulding grain / brushing),
optional diamond-cut edges, AO-masked dust and faint smudges. preset(kind) returns finishes tuned on the KX90 GPU
(~/projects/3d-modeling/reference/kx90-gpu); start from those and change one thing at a time. Lengths are metres in object space, so
the micro textures keep real scale whatever the object.
"""
import bpy


def _n(nt, kind, **props):
    n = nt.nodes.new(kind)
    for k, v in props.items():
        setattr(n, k, v)
    return n


def _in(node, name, value):
    node.inputs[name].default_value = value


def _mix_col(nt, fac, a, b):
    m = _n(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MIX")
    L = nt.links
    L.new(fac, m.inputs["Factor"])
    for sock, val in ((m.inputs[6], a), (m.inputs[7], b)):
        if isinstance(val, tuple):
            sock.default_value = (*val, 1.0) if len(val) == 3 else val
        else:
            L.new(val, sock)
    return m.outputs[2]


def _mix_f(nt, fac, a, b):
    m = _n(nt, "ShaderNodeMix", data_type="FLOAT")
    L = nt.links
    L.new(fac, m.inputs["Factor"])
    for sock, val in ((m.inputs[2], a), (m.inputs[3], b)):
        if isinstance(val, (int, float)):
            sock.default_value = val
        else:
            L.new(val, sock)
    return m.outputs[0]


def _math(nt, op, a, b=0.0, clamp=False):
    m = _n(nt, "ShaderNodeMath", operation=op, use_clamp=clamp)
    for sock, val in ((m.inputs[0], a), (m.inputs[1], b)):
        if isinstance(val, (int, float)):
            sock.default_value = val
        else:
            nt.links.new(val, sock)
    return m.outputs[0]


def _range(nt, val, a0, a1, b0=0.0, b1=1.0):
    m = _n(nt, "ShaderNodeMapRange", clamp=True)
    nt.links.new(val, m.inputs["Value"])
    _in(m, "From Min", a0); _in(m, "From Max", a1); _in(m, "To Min", b0); _in(m, "To Max", b1)
    return m.outputs["Result"]


def _noise(nt, vec, scale, detail=2.0, rough=0.5, stretch=None):
    if stretch:
        mp = _n(nt, "ShaderNodeMapping")
        nt.links.new(vec, mp.inputs["Vector"])
        mp.inputs["Scale"].default_value = stretch
        vec = mp.outputs["Vector"]
    t = _n(nt, "ShaderNodeTexNoise")
    nt.links.new(vec, t.inputs["Vector"])
    _in(t, "Scale", scale); _in(t, "Detail", detail); _in(t, "Roughness", rough)
    return t.outputs["Fac"]


def pbr(name, base, metallic=0.0, rough=0.5, *, rough_var=0.06, micro=(3000.0, 0.05), brushed=None,
        aniso=0.0, edge=None, dust=0.0, smudge=0.0, coat=0.0, coat_rough=0.1, base_var=0.015, ior=1.5,
        emission=None, spec=0.5, traces=False, sheen=0.0, emit_span=(-0.16, 0.16), led_pitch=0.0083):
    """brushed: axis 'X'|'Y'|'Z' for linear brushing; edge: (colour, roughness) for diamond-cut chamfers;
    emission: (colour ramp stops [(pos, rgb)], strength): a gradient along object X over emit_span (metres),
    modulated by LED hotspots every led_pitch metres (None = flat). Its strength lives in a Value node named "glow",
    which render.py and export_game.py set; never bake a flat white emitter."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    L = nt.links
    out = _n(nt, "ShaderNodeOutputMaterial")
    bs = _n(nt, "ShaderNodeBsdfPrincipled")
    L.new(bs.outputs[0], out.inputs["Surface"])
    tc = _n(nt, "ShaderNodeTexCoord")
    co = tc.outputs["Object"]

    # --- base colour with low-frequency variation (no real part is one flat value)
    var = _noise(nt, co, 18.0, 3.0)
    col = _mix_col(nt, _range(nt, var, 0.3, 0.7), tuple(c * (1 - base_var) for c in base), tuple(min(1, c * (1 + base_var)) for c in base))

    # --- roughness: base + mid-frequency variation + smudges
    rv = _noise(nt, co, 120.0, 4.0)
    r = _math(nt, "ADD", rough, _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", rv, 0.5), rough_var * 2))
    if smudge:
        sm = _range(nt, _noise(nt, co, 9.0, 6.0, 0.65), 0.52, 0.72)
        sm = _math(nt, "MULTIPLY", sm, _range(nt, _noise(nt, co, 700.0, 2.0), 0.35, 0.65))   # fingerprint ridges
        r = _mix_f(nt, _math(nt, "MULTIPLY", sm, smudge * 4, clamp=True), r, max(0.05, rough * 0.45))

    # --- micro surface: bump from fine noise, plus brushing
    h = _math(nt, "MULTIPLY", _noise(nt, co, micro[0], 2.0, 0.6), 1.0)
    if brushed:
        st = {"X": (25.0, 2500.0, 2500.0), "Y": (2500.0, 25.0, 2500.0), "Z": (2500.0, 2500.0, 25.0)}[brushed]
        br = _noise(nt, co, 1.0, 6.0, 0.7, stretch=st)
        h = _math(nt, "ADD", _math(nt, "MULTIPLY", h, 0.4), br)
        r = _math(nt, "ADD", r, _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", br, 0.5), 0.10))
    if traces:   # PCB copper under the solder mask: straight runs along X and Y at 0.9 mm pitch, gated into segments
        sep_t = _n(nt, "ShaderNodeSeparateXYZ")
        L.new(co, sep_t.inputs[0])
        tr = None
        for axis, seed_off in (("X", 0.0), ("Y", 7.3)):
            wave = _math(nt, "SINE", _math(nt, "MULTIPLY", sep_t.outputs["Y" if axis == "X" else "X"], 2 * 3.14159 / 0.0009))
            line = _range(nt, wave, 0.80, 0.98)
            gate_vec = _n(nt, "ShaderNodeVectorMath", operation="ADD")
            L.new(co, gate_vec.inputs[0]); gate_vec.inputs[1].default_value = (seed_off, seed_off, 0.0)
            gate = _range(nt, _noise(nt, gate_vec.outputs[0], 70.0, 1.0), 0.50, 0.53)
            seg = _math(nt, "MULTIPLY", line, gate)
            tr = seg if tr is None else _math(nt, "MAXIMUM", tr, seg)
        h = _math(nt, "ADD", h, _math(nt, "MULTIPLY", tr, 2.0))
        col = _mix_col(nt, _math(nt, "MULTIPLY", tr, 0.35), col, (0.022, 0.030, 0.026))
    bump = _n(nt, "ShaderNodeBump")
    _in(bump, "Strength", micro[1]); _in(bump, "Distance", 0.0002)
    L.new(h, bump.inputs["Height"])
    nrm = bump.outputs["Normal"]

    # --- diamond-cut / worn edges: bevel-normal vs true normal
    if edge:
        bv = _n(nt, "ShaderNodeBevel", samples=8)
        _in(bv, "Radius", 0.00045)
        L.new(nrm, bv.inputs["Normal"])
        geo = _n(nt, "ShaderNodeNewGeometry")
        dp = _n(nt, "ShaderNodeVectorMath", operation="DOT_PRODUCT")
        L.new(bv.outputs["Normal"], dp.inputs[0]); L.new(geo.outputs["Normal"], dp.inputs[1])
        e = _range(nt, dp.outputs["Value"], 0.995, 0.93)
        col = _mix_col(nt, e, col, edge[0])
        r = _mix_f(nt, e, r, edge[1])
        nrm = bv.outputs["Normal"]

    # --- dust in crevices (AO) and a faint film on top faces
    if dust:
        ao = _n(nt, "ShaderNodeAmbientOcclusion", samples=8, only_local=True)
        _in(ao, "Distance", 0.006)
        cav = _range(nt, ao.outputs["AO"], 0.85, 0.35)
        sp = _range(nt, _noise(nt, co, 400.0, 3.0), 0.45, 0.75)
        d = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", cav, sp), dust, clamp=True)
        col = _mix_col(nt, d, col, (0.21, 0.205, 0.195))
        r = _mix_f(nt, d, r, 0.92)

    L.new(col, bs.inputs["Base Color"])
    L.new(_math(nt, "MAXIMUM", r, 0.03), bs.inputs["Roughness"])
    L.new(nrm, bs.inputs["Normal"])
    _in(bs, "Metallic", metallic)
    _in(bs, "IOR", ior)
    _in(bs, "Specular IOR Level", spec)
    if aniso:
        _in(bs, "Anisotropic", aniso)
        tg = _n(nt, "ShaderNodeTangent", direction_type="RADIAL", axis=brushed or "Z")
        L.new(tg.outputs["Tangent"], bs.inputs["Tangent"])
    if coat:
        _in(bs, "Coat Weight", coat); _in(bs, "Coat Roughness", coat_rough)
    if sheen:
        _in(bs, "Sheen Weight", sheen)
    if emission:
        stops, strength = emission
        sep = _n(nt, "ShaderNodeSeparateXYZ")
        L.new(co, sep.inputs[0])
        ramp = _n(nt, "ShaderNodeValToRGB")
        L.new(_range(nt, sep.outputs["X"], *emit_span), ramp.inputs["Fac"])
        els = ramp.color_ramp.elements
        els[0].position, els[0].color = stops[0][0], (*stops[0][1], 1)
        els[1].position, els[1].color = stops[-1][0], (*stops[-1][1], 1)
        for pos, rgb in stops[1:-1]:
            e_ = els.new(pos); e_.color = (*rgb, 1)
        L.new(ramp.outputs["Color"], bs.inputs["Emission Color"])
        glow = _n(nt, "ShaderNodeValue", label="glow")
        glow.name = "glow"
        glow.outputs[0].default_value = strength
        # LEDs at 8.3 mm pitch behind the diffuser: soft hotspots, not a flat strip
        if led_pitch:
            led = _math(nt, "SINE", _math(nt, "MULTIPLY", sep.outputs["X"], 2 * 3.14159 / led_pitch))
            led = _range(nt, led, -1.0, 1.0, 0.55, 1.0)
            L.new(_math(nt, "MULTIPLY", glow.outputs[0], led), bs.inputs["Emission Strength"])
        else:
            L.new(glow.outputs[0], bs.inputs["Emission Strength"])
    return m


GM = (0.62, 0.63, 0.65)         # bright machined aluminium, for edge=(GM, rough)

# Finishes tuned in 6 review rounds on the KX90 GPU. (base, metallic, rough, keyword options)
PRESETS = {
    "anodized_dark":   ((0.050, 0.052, 0.058), 1.0, 0.40, dict(micro=(9000, 0.10), rough_var=0.03, smudge=0.03, dust=0.2)),
    "anodized_emboss": ((0.060, 0.062, 0.068), 1.0, 0.22, dict(micro=(9000, 0.03), edge=(GM, 0.12))),
    "machined_alu":    ((0.26, 0.265, 0.275), 1.0, 0.34, dict(micro=(9000, 0.06), rough_var=0.02, smudge=0.015, dust=0.12)),
    "diamond_chamfer": ((0.86, 0.87, 0.89), 1.0, 0.07, dict(micro=(9000, 0.01), rough_var=0.01, brushed="Z", aniso=0.3)),
    "raw_alu":         ((0.52, 0.53, 0.54), 1.0, 0.40, dict(micro=(6000, 0.05), rough_var=0.08, dust=0.30)),
    "black_metal":     ((0.035, 0.036, 0.040), 1.0, 0.45, dict(micro=(8000, 0.08), edge=(GM, 0.2), dust=0.3)),
    "nickel":          ((0.66, 0.63, 0.58), 1.0, 0.20, dict(micro=(6000, 0.03), rough_var=0.05)),
    "gold":            ((1.00, 0.77, 0.36), 1.0, 0.16, dict(micro=(8000, 0.02), rough_var=0.04)),
    "brushed_steel":   ((0.48, 0.48, 0.49), 1.0, 0.30, dict(micro=(6000, 0.04), brushed="Y", aniso=0.5,
                                                          edge=((0.75, 0.75, 0.76), 0.15), smudge=0.05)),
    "bright_nickel":   ((0.70, 0.70, 0.70), 1.0, 0.24, dict(micro=(6000, 0.02))),
    "black_oxide":     ((0.030, 0.030, 0.032), 1.0, 0.33, dict(micro=(6000, 0.03), edge=((0.30, 0.30, 0.31), 0.2))),
    "polymer_can":     ((0.38, 0.38, 0.40), 1.0, 0.32, dict(micro=(5000, 0.04), edge=((0.7, 0.7, 0.72), 0.15))),
    "matte_plastic":   ((0.020, 0.020, 0.022), 0.0, 0.52, dict(micro=(5000, 0.18), rough_var=0.07, smudge=0.05,
                                                          dust=0.35, sheen=0.05)),
    "satin_plastic":   ((0.016, 0.016, 0.018), 0.0, 0.30, dict(micro=(4000, 0.03), rough_var=0.05, smudge=0.03,
                                                          dust=0.2, sheen=0.1)),
    "moulded_plastic": ((0.020, 0.020, 0.022), 0.0, 0.38, dict(micro=(5000, 0.06), dust=0.2)),
    "nylon":           ((0.022, 0.022, 0.024), 0.0, 0.48, dict(micro=(4000, 0.08), dust=0.3)),
    "paper_label":     ((0.028, 0.028, 0.032), 0.0, 0.62, dict(micro=(3000, 0.02))),
    "soldermask":      ((0.010, 0.012, 0.011), 0.0, 0.32, dict(micro=(3000, 0.03), coat=0.7, coat_rough=0.12, traces=True)),
    "ink_dark":        ((0.015, 0.015, 0.016), 0.0, 0.55, dict(micro=(3000, 0.01))),
    "ink_light":       ((0.62, 0.63, 0.64), 0.0, 0.48, dict(micro=(3000, 0.01))),
    "diffuser":        ((0.10, 0.11, 0.11), 0.0, 0.25, dict(micro=(4000, 0.02), rough_var=0.02,
                        emission=([(0.0, (0.10, 1.00, 0.20)), (0.5, (0.00, 0.85, 0.60)), (1.0, (0.10, 1.00, 0.20))], 4.0))),
}


def preset(kind, name=None, base=None, metallic=None, rough=None, **over):
    """A tuned finish by name, with any pbr() argument overridden, e.g. preset("matte_plastic", base=(0.3, 0.02, 0.02))."""
    b, m, r, kw = PRESETS[kind]
    kw = {**kw, **over}
    return pbr(name or kind, b if base is None else base, m if metallic is None else metallic,
               r if rough is None else rough, **kw)
