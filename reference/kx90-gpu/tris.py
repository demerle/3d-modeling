import bpy
dg = bpy.context.evaluated_depsgraph_get()
rows = []
for o in bpy.context.scene.objects:
    if o.type == "MESH" and not o.hide_render:
        rows.append((sum(len(p.vertices) - 2 for p in o.evaluated_get(dg).data.polygons), o.name))
agg = {}
for t, n in rows:
    k = n.rstrip("0123456789.+-").split("_")[0].split("{")[0]
    agg[k] = agg.get(k, 0) + t
for k, v in sorted(agg.items(), key=lambda kv: -kv[1]):
    print(f"TRIS {v:8d} {k}")
print("TRIS total", sum(t for t, _ in rows))
