extends SceneTree
# godot --headless --path . -s check.gd -- res://models/x.glb  → prints CHECK {json}
func _init():
	var args = OS.get_cmdline_user_args()
	var out = {}
	for p in args:
		var r = {"ok": false}
		var res = load(p)
		if res == null:
			r["error"] = "load failed"
		else:
			var inst = res.instantiate()
			var meshes = []
			_collect(inst, meshes)
			var surfaces = 0; var tris = 0; var mats = 0; var tex = 0
			for mi in meshes:
				var m: Mesh = mi.mesh
				for s in m.get_surface_count():
					surfaces += 1
					var arr = m.surface_get_arrays(s)
					var idx = arr[Mesh.ARRAY_INDEX]
					tris += (idx.size() if idx != null else arr[Mesh.ARRAY_VERTEX].size()) / 3
					var mat = m.surface_get_material(s)
					if mat: mats += 1
					if mat is StandardMaterial3D:
						if mat.albedo_texture: tex += 1
						if mat.normal_enabled and mat.normal_texture: tex += 1
						if mat.roughness_texture: tex += 1
			r = {"ok": true, "mesh_instances": meshes.size(), "surfaces": surfaces, "tris": tris, "materials": mats, "textures": tex,
				"skeleton": inst.find_children("*", "Skeleton3D", true, false).size(),
				"anim_players": inst.find_children("*", "AnimationPlayer", true, false).size()}
			inst.free()
		out[p] = r
	print("CHECK " + JSON.stringify(out))
	quit()

func _collect(n, acc):
	if n is MeshInstance3D and n.mesh: acc.append(n)
	for c in n.get_children(): _collect(c, acc)
