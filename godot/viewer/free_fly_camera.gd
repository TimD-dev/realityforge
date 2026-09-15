extends Camera3D
## Free-fly camera for inspecting an asset from every angle.
##
## Hold the left or right mouse button to look around. WASD moves, Ctrl and Space move
## down and up, Shift moves faster, and the scroll wheel changes the base speed.
## Escape releases the mouse.

const SPEED_STEP := 1.25
const MAX_PITCH := PI / 2 - 0.01

@export var speed := 5.0
@export var fast_multiplier := 4.0
@export var mouse_sensitivity := 0.002

var _yaw := 0.0
var _pitch := 0.0


func _ready() -> void:
	_yaw = rotation.y
	_pitch = rotation.x


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseButton:
		_handle_mouse_button(event)
	elif event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		_yaw -= event.relative.x * mouse_sensitivity
		_pitch = clampf(_pitch - event.relative.y * mouse_sensitivity, -MAX_PITCH, MAX_PITCH)
		rotation = Vector3(_pitch, _yaw, 0.0)
	elif event.is_action_pressed("ui_cancel"):
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


func _handle_mouse_button(event: InputEventMouseButton) -> void:
	match event.button_index:
		MOUSE_BUTTON_LEFT, MOUSE_BUTTON_RIGHT:
			Input.mouse_mode = Input.MOUSE_MODE_CAPTURED if event.pressed else Input.MOUSE_MODE_VISIBLE
		MOUSE_BUTTON_WHEEL_UP:
			if event.pressed:
				speed *= SPEED_STEP
		MOUSE_BUTTON_WHEEL_DOWN:
			if event.pressed:
				speed /= SPEED_STEP


func _process(delta: float) -> void:
	var direction := Vector3.ZERO
	if Input.is_physical_key_pressed(KEY_W):
		direction -= basis.z
	if Input.is_physical_key_pressed(KEY_S):
		direction += basis.z
	if Input.is_physical_key_pressed(KEY_A):
		direction -= basis.x
	if Input.is_physical_key_pressed(KEY_D):
		direction += basis.x
	if Input.is_physical_key_pressed(KEY_CTRL):
		direction -= Vector3.UP
	if Input.is_physical_key_pressed(KEY_SPACE):
		direction += Vector3.UP
	if direction == Vector3.ZERO:
		return
	var current_speed := speed * fast_multiplier if Input.is_physical_key_pressed(KEY_SHIFT) else speed
	position += direction.normalized() * current_speed * delta
