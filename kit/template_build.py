"""template_build.py OUT.blend [--game]: worked template for a hero asset (a fictional "VOLTA 20K" power bank).

Copy this file, keep the structure, replace the parts. It shows every technique AGENTS.md asks for:
real dimensions, bevels on every hard edge, a diamond-cut chamfer via the bevel's material slot, EXACT booleans,
instanced screws, an emissive part, text labels skipped in --game, and one parent empty at the end.
Convention: metres, Z up, front faces -Y, sitting on z=0. Overall 150 x 72 x 22 mm.
"""
import math
import os
import sys

sys.path.insert(0, os.path.expanduser("~/projects/3d-modeling/kit"))
import herokit as K  # noqa: E402
import matlib as M  # noqa: E402

L, W, H = 0.150, 0.072, 0.022        # body length (X), width (Y), height (Z)
R = 0.012                             # corner radius in plan
POCKET = 0.0008                       # depth of the top pocket the soft-touch panel sits in


def end_prism(name, pts_zy, x0, x1):
    """A prism along X from a 2D outline given as (-z, y) points: for cuts and parts on the end faces."""
    o = K.outline_prism(name, pts_zy, x0, x1)
    o.rotation_euler = (0, math.pi / 2, 0)        # local (u, v, w) -> world (-z, y, x)
    return o


def pill(w, h, cz, cy):
    """Stadium outline (USB-C shape) of width w along Y and height h along Z, centred at (cz, cy), in (-z, y)."""
    return K.rrect(h, w, h / 2 * 0.98, cx=-cz, cy=cy, seg=8)


def shell():
    o = K.outline_prism("shell", K.rrect(L, W, R, seg=16), 0.0, H)
    pocket = K.outline_prism("pocket", K.rrect(L - 0.016, W - 0.016, R - 0.006, seg=16), H - POCKET, H + 0.001)
    groove_o = K.outline_prism("groove", K.rrect(L + 0.004, W + 0.004, R + 0.002, seg=16), 0.0105, 0.0113)
    K.cut(groove_o, K.outline_prism("gin", K.rrect(L - 0.0012, W - 0.0012, R - 0.0006, seg=16), 0.0100, 0.0120))
    ports = [end_prism(f"usbc_cut{i}", pill(0.0090, 0.0032, 0.0090, y), -L / 2 - 0.002, -L / 2 + 0.007)
             for i, y in enumerate((-0.012, 0.012))]
    button = K.outline_prism("btn_cut", K.rrect(0.014, 0.0040, 0.0019), 0.0, 0.004)
    button.rotation_euler = (math.pi / 2, 0, 0)    # through the front (-Y) face
    button.location = (0.035, -W / 2 + 0.0015, 0.0150)
    K.cut(o, pocket, groove_o, *ports, button)
    K.assign(o, M.preset("machined_alu", "shell_alu", base=(0.17, 0.18, 0.20)), M.preset("diamond_chamfer"))
    return K.finish(o, bevel=0.0009, seg=3, edge_slot=1)


def panel():
    o = K.outline_prism("panel", K.rrect(L - 0.0164, W - 0.0164, R - 0.0062, seg=16), H - POCKET, H - 0.0002)
    K.assign(o, M.preset("matte_plastic", "softtouch"))
    return K.finish(o, bevel=0.0004, seg=2)


def usb_ports():
    out = []
    for i, y in enumerate((-0.012, 0.012)):
        shell_o = end_prism(f"usbc{i}", pill(0.0086, 0.0028, 0.0090, y), -L / 2 + 0.0004, -L / 2 + 0.0065)
        K.cut(shell_o, end_prism(f"usbc_in{i}", pill(0.0080, 0.0022, 0.0090, y), -L / 2, -L / 2 + 0.0060))
        tongue = K.box(f"tongue{i}", -L / 2 + 0.0015, -L / 2 + 0.0062, y - 0.0033, y + 0.0033, 0.00865, 0.00935)
        K.assign(shell_o, M.preset("bright_nickel", "port_nickel"))
        K.assign(tongue, M.preset("nylon", "port_tongue"))
        out += [K.finish(shell_o, bevel=0.0002, seg=1), K.finish(tongue, bevel=0.0002, seg=1)]
    return out


def button():
    o = K.outline_prism("button", K.rrect(0.0132, 0.0032, 0.0015), -0.0005, 0.0022)
    o.rotation_euler = (math.pi / 2, 0, 0)
    o.location = (0.035, -W / 2 + 0.0015, 0.0150)
    K.assign(o, M.preset("brushed_steel", "button_steel"))
    return K.finish(o, bevel=0.0004, seg=2)


def leds():
    blue = [(0.0, (0.15, 0.55, 1.0)), (1.0, (0.15, 0.55, 1.0))]
    mat = M.preset("diffuser", "led_blue", emission=(blue, 4.0), led_pitch=None)
    out = []
    for i in range(4):
        o = K.cyl(f"led{i}", 0.0009, H - POCKET, H - 0.00005, x=0.045 + i * 0.0045, y=-0.022, n=24)
        out.append(K.finish(K.assign(o, mat), bevel=0.0002, seg=1))
    return out


def feet_and_screws():
    foot_mat = M.preset("matte_plastic", "rubber_foot", rough=0.75)
    spots = [(sx * (L / 2 - 0.016), sy * (W / 2 - 0.012)) for sx in (-1, 1) for sy in (-1, 1)]
    out = [K.finish(K.assign(K.cyl(f"foot{i}", 0.0045, -0.0010, 0.0002, x=x, y=y, n=48), foot_mat), bevel=0.0004, seg=2)
           for i, (x, y) in enumerate(spots)]
    src = K.cyl("screw_src", 0.0016, 0.0, 0.0005, n=32)
    K.cut(src, K.cyl("hexkey", 0.0007, 0.0002, 0.001, n=6))
    K.finish(K.assign(src, M.preset("black_oxide", "screw")), bevel=0.00015, seg=1)
    for i, (x, y) in enumerate(spots):
        out.append(K.instance(src, f"screw{i}", (x * 0.62, y * 0.55, 0.0002), rot=(math.pi, 0, 0)))
    K.hide_template(src)
    return out


def labels():
    ink = M.preset("ink_light")
    K.assign(K.text("brand", "VOLTA", 0.0085, (-0.030, 0.006, H - 0.0002), extrude=0.00004, font=K.FONT_BLACK,
                    spacing=1.25), ink)
    K.assign(K.text("model", "20 000 mAh  ·  65 W", 0.0032, (-0.030, -0.006, H - 0.0002), extrude=0.00003), ink)
    K.assign(K.text("bottom", "MODEL VB-20K   5V⎓3A  9V⎓3A  20V⎓3.25A", 0.0024, (0, 0, -0.00002),
                    rot=(math.pi, 0, 0), extrude=0.00003), ink)


def main():
    K.reset()
    shell(); panel(); usb_ports(); button(); leds(); feet_and_screws()
    if not K.LOW:
        labels()
    K.save("POWERBANK")


main()
