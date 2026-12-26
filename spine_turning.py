import bpy
from collections import namedtuple
from math import pi
from mathutils import Matrix, Vector
from . import spine_settings

#region Types

Turning = namedtuple("Turning", [
    "targets",
    "pivot",
    "axis"
])

Directions = namedtuple("Directions", [
    "turning",
    "count"
])

TargetState = namedtuple("TargetState", [
    "target",
    "basis_matrix"
])

class TurningError(Exception):
    """The chosen object can't be turned"""

#endregion

#region Constants

FULL_TURN_DEGREES = 360
TURN_TOLERANCE = 1e-3
AXIS_VECTORS = {
    spine_settings.TURN_AXIS_X: Vector((1.0, 0.0, 0.0)),
    spine_settings.TURN_AXIS_Y: Vector((0.0, 1.0, 0.0)),
    spine_settings.TURN_AXIS_Z: Vector((0.0, 0.0, 1.0)),
}

#endregion

#region Targets

def resolve_ancestors(scene_object):
    ancestors = []
    ancestor = scene_object
    while ancestor is not None:
        ancestors.append(ancestor)
        ancestor = ancestor.parent
    return ancestors

def resolve_roots(objects):
    roots = []
    for geometry in objects:
        root = resolve_ancestors(geometry)[-1]
        if root not in roots:
            roots.append(root)
    return roots

def resolve_targets(scene, rig, objects):
    picked_target = scene.spine_turntable_object
    default_targets = [rig] if rig is not None else resolve_roots(objects)
    return [picked_target] if picked_target is not None else default_targets

def resolve_pivot(targets):
    return targets[0].matrix_world.translation.copy() if len(targets) == 1 else Vector((0.0, 0.0, 0.0))

def is_turning(turning, geometry):
    return any(ancestor in turning.targets for ancestor in resolve_ancestors(geometry))

def check_turning(turning, camera, objects):
    is_anything_turning = any(is_turning(turning, geometry) for geometry in objects)
    if is_turning(turning, camera):
        raise TurningError("The camera would turn too. Pick an object in Turn that the camera isn't attached to")
    if not is_anything_turning:
        raise TurningError(f"Nothing that is exported belongs to '{turning.targets[0].name}', the object picked in Turn")

#endregion

#region Building

def build_turning(scene, rig, objects):
    targets = resolve_targets(scene, rig, objects)
    pivot = resolve_pivot(targets)
    axis = AXIS_VECTORS[scene.spine_turntable_axis]
    turning = Turning(targets, pivot, axis)
    check_turning(turning, scene.camera, objects)
    return turning

def resolve_turning(scene, rig, objects):
    is_needed = scene.spine_use_turntable or scene.spine_use_directions
    return build_turning(scene, rig, objects) if is_needed else None

def resolve_directions(scene, turning):
    return Directions(turning, scene.spine_direction_count) if scene.spine_use_directions else None

#endregion

#region Direction Names

def resolve_direction_angles(directions):
    return [FULL_TURN_DEGREES * index / directions.count for index in range(directions.count)]

def format_angle(angle):
    is_whole = abs(angle - round(angle)) < 1e-6
    return f"{round(angle):03d}" if is_whole else f"{angle:05.1f}"

def resolve_direction_name(name, angle):
    return f"{name}_{format_angle(angle)}"

#endregion

#region Turning

def calculate_turn_matrix(turning, angle):
    angle_radians = 2 * pi * (angle % FULL_TURN_DEGREES) / FULL_TURN_DEGREES
    to_pivot = Matrix.Translation(-turning.pivot)
    from_pivot = Matrix.Translation(turning.pivot)
    return from_pivot @ Matrix.Rotation(angle_radians, 4, turning.axis) @ to_pivot

def capture_target_states(turning):
    return [TargetState(target, target.matrix_basis.copy()) for target in turning.targets]

def restore_target_bases(target_states):
    for target_state in target_states:
        target_state.target.matrix_basis = target_state.basis_matrix

def restore_targets(target_states):
    restore_target_bases(target_states)
    bpy.context.view_layer.update()

def measure_matrix_difference(first_matrix, second_matrix):
    return max(abs(first - second) for first_row, second_row in zip(first_matrix, second_matrix) for first, second in zip(first_row, second_row))

def check_turned_matrix(target, turned_matrix):
    tolerance = TURN_TOLERANCE * max(1.0, turned_matrix.translation.length)
    if measure_matrix_difference(target.matrix_world, turned_matrix) > tolerance:
        raise TurningError(f"'{target.name}' can't be turned, because a constraint or a driver holds it. Parent it to an empty and pick that empty in Turn")

def turn_targets(turning, angle):
    turn_matrix = calculate_turn_matrix(turning, angle)
    turned_matrices = [turn_matrix @ target.matrix_world for target in turning.targets]
    for target, turned_matrix in zip(turning.targets, turned_matrices):
        target.matrix_world = turned_matrix
    bpy.context.view_layer.update()
    for target, turned_matrix in zip(turning.targets, turned_matrices):
        check_turned_matrix(target, turned_matrix)

def show_turned_pose(turning, target_states, angle):
    restore_targets(target_states)
    turn_targets(turning, angle)

def show_turned_frame(turning, target_states, angle, frame):
    restore_target_bases(target_states)
    bpy.context.scene.frame_set(frame)
    turn_targets(turning, angle)

#endregion
