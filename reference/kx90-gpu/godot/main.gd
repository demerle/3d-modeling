extends Node3D
# Real-time check of the exported GPU: studio and night moods, screenshots from fixed cameras, then quit.
# Card frame in Godot (glTF Y-up): length along X, thickness along Y (fans up), height along -Z.

const CENTER := Vector3(0.0, 0.03, -0.064)
var shots := [
	["hero", Vector3(0.36, 0.36, 0.30), CENTER, 34.0],
	["top", Vector3(0.05, 0.20, -0.42), Vector3(0.0, 0.03, -0.114), 40.0],
	["close", Vector3(0.16, 0.17, 0.10), Vector3(0.06, 0.04, -0.03), 30.0],
]
var mood := "studio"
var out_dir := ""

func _ready() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--mood="):
			mood = a.substr(7)
		elif a.begins_with("--out="):
			out_dir = a.substr(6)
	var gpu: Node3D = load("res://kx90_gpu.glb").instantiate()
	add_child(gpu)
	_environment()
	_floor()
	_lights()
	var cam := Camera3D.new()
	add_child(cam)
	cam.current = true
	cam.near = 0.01
	await get_tree().process_frame
	for s in shots:
		cam.fov = s[3]
		cam.look_at_from_position(s[1], s[2], Vector3.UP)
		for i in 45:                       # let TAA, SSR and auto-exposure settle
			await get_tree().process_frame
		var img := get_viewport().get_texture().get_image()
		img.save_png("%s/%s_%s.png" % [out_dir, mood, s[0]])
		print("SHOT ", s[0])
	get_tree().quit()

func _environment() -> void:
	var env := Environment.new()
	var sky := Sky.new()
	var mat := PanoramaSkyMaterial.new()
	mat.panorama = load("res://studio.hdr")
	sky.sky_material = mat
	env.sky = sky
	env.sky_rotation = Vector3(0, deg_to_rad(110), 0)
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color(0.012, 0.012, 0.014) if mood == "night" else Color(0.05, 0.05, 0.055)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.ambient_light_energy = 0.08 if mood == "night" else 0.5
	env.ambient_light_sky_contribution = 1.0
	env.tonemap_mode = Environment.TONE_MAPPER_AGX
	env.ssao_enabled = true
	env.ssao_radius = 0.02
	env.ssao_intensity = 1.5
	env.ssr_enabled = true
	env.ssr_max_steps = 96
	env.glow_enabled = true
	env.glow_intensity = 0.6
	env.glow_bloom = 0.05
	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)

func _floor() -> void:
	var m := MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(4, 4)
	m.mesh = pm
	var fm := StandardMaterial3D.new()
	fm.albedo_color = Color(0.03, 0.03, 0.033) if mood == "night" else Color(0.06, 0.06, 0.065)
	fm.roughness = 0.35 if mood == "night" else 0.5
	m.material_override = fm
	m.position.y = -0.0012
	add_child(m)

func _spot(pos: Vector3, col: Color, energy: float, rng: float = 2.0, angle: float = 35.0, size: float = 0.15) -> void:
	var l := SpotLight3D.new()
	l.light_color = col
	l.light_energy = energy
	l.spot_range = rng
	l.spot_angle = angle
	l.light_size = size
	l.shadow_enabled = true
	add_child(l)
	l.look_at_from_position(pos, CENTER, Vector3.UP)

func _lights() -> void:
	if mood == "night":
		_spot(Vector3(0.55, 0.45, 0.35), Color(0.2, 0.75, 1.0), 6.0)
		_spot(Vector3(-0.55, 0.25, -0.55), Color(1.0, 0.15, 0.55), 9.0, 2.0, 30.0)
		_spot(Vector3(0.0, 0.9, 0.0), Color(0.8, 0.85, 1.0), 0.6, 2.0, 40.0, 0.4)
	else:
		var d := DirectionalLight3D.new()
		d.light_energy = 1.1
		d.light_angular_distance = 6.0
		d.shadow_enabled = true
		d.directional_shadow_max_distance = 3.0
		add_child(d)
		d.look_at_from_position(Vector3(-0.45, 0.70, 0.40), CENTER, Vector3.UP)
		_spot(Vector3(0.10, 0.30, -0.75), Color(1, 1, 1), 5.0, 2.0, 40.0, 0.4)   # rim
		_spot(Vector3(0.60, 0.25, 0.30), Color(0.92, 0.95, 1.0), 1.5)          # fill
