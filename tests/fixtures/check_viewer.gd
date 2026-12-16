extends SceneTree
## Headless checks for the viewer Godot project.
##
## Run from a project folder that has already been imported:
##   godot --headless --path godot/viewer -s tests/fixtures/check_viewer.gd [-- res://assets/x.glb ...]
## Every user argument names a GLB that must have imported as a textured scene.
## Prints one FAIL line per unmet expectation and exits non-zero if there were any.

var _failures: PackedStringArray = []


func _initialize() -> void:
	_check_main_scene()
	for glb_path in OS.get_cmdline_user_args():
		_check_textured_glb(glb_path)
	for failure in _failures:
		printerr("FAIL: " + failure)
	print("viewer checks: %d failure(s)" % _failures.size())
	quit(1 if _failures.size() > 0 else 0)


func _expect(condition: bool, message: String) -> void:
	if not condition:
		_failures.append(message)


func _check_main_scene() -> void:
	var scene_path: String = ProjectSettings.get_setting("application/run/main_scene", "")
	_expect(scene_path != "", "project has no main scene")
	if scene_path == "":
		return
	var packed := load(scene_path) as PackedScene
	_expect(packed != null, "main scene %s does not load" % scene_path)
	if packed == null:
		return
	var root := packed.instantiate()

	var cameras := root.find_children("*", "Camera3D", true, false)
	_expect(cameras.size() == 1, "expected one Camera3D, found %d" % cameras.size())
	if cameras.size() == 1:
		var script: Script = cameras[0].get_script()
		_expect(script != null, "camera has no script attached")
		if script != null:
			_expect(
				script.resource_path.get_file() == "free_fly_camera.gd",
				"camera script is %s, expected free_fly_camera.gd" % script.resource_path
			)

	var lights := root.find_children("*", "DirectionalLight3D", true, false)
	_expect(lights.size() >= 1, "no DirectionalLight3D in the main scene")

	var environments := root.find_children("*", "WorldEnvironment", true, false)
	_expect(environments.size() == 1, "expected one WorldEnvironment, found %d" % environments.size())
	if environments.size() == 1:
		_expect(environments[0].environment != null, "WorldEnvironment has no Environment resource")

	root.free()


func _check_textured_glb(glb_path: String) -> void:
	var packed := load(glb_path) as PackedScene
	_expect(packed != null, "%s did not import as a scene" % glb_path)
	if packed == null:
		return
	var root := packed.instantiate()
	var mesh_instances := root.find_children("*", "MeshInstance3D", true, false)
	_expect(mesh_instances.size() >= 1, "%s has no MeshInstance3D" % glb_path)
	var textured := false
	for mesh_instance in mesh_instances:
		var mesh: Mesh = mesh_instance.mesh
		if mesh == null:
			continue
		for surface in mesh.get_surface_count():
			var material := mesh_instance.get_active_material(surface) as BaseMaterial3D
			if material != null and material.albedo_texture != null:
				textured = true
	_expect(textured, "%s has no surface with an albedo texture" % glb_path)
	root.free()
